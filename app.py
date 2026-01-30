import subprocess
import time
import re
import os
import sys
import asyncio
from datetime import datetime
from pathlib import Path
from plyer import notification
import pandas as pd
import matplotlib.pyplot as plt
from io import BytesIO
from telegram import Bot

# ---------------- CONFIG ----------------
PING_HOST = "8.8.8.8"
CHECK_INTERVAL = 5
MIN_SIGNAL_OK = 50

# Diretório base do script
BASE_DIR = Path(__file__).parent.resolve()
CSV_FILE = BASE_DIR / "wifi_history.csv"
LOG_FILE = BASE_DIR / "wifi_monitor.log"
LOCK_FILE = BASE_DIR / "wifi_monitor.lock"

# Credenciais do Telegram via variáveis de ambiente
TELEGRAM_TOKEN = os.environ.get("TELEGRAM_TOKEN", "")
TELEGRAM_CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID", "")

SUMMARY_HOUR = 22  # Envia resumo às 22h
# ----------------------------------------

def check_single_instance():
    """Garante que apenas uma instância está a correr."""
    if LOCK_FILE.exists():
        try:
            pid = int(LOCK_FILE.read_text().strip())
            # Verifica se o processo ainda existe (Windows)
            result = subprocess.run(
                f'tasklist /FI "PID eq {pid}" /FO CSV /NH',
                shell=True, capture_output=True, text=True
            )
            if str(pid) in result.stdout:
                print(f"Outra instância já está a correr (PID: {pid}). A sair.")
                sys.exit(1)
        except (ValueError, subprocess.SubprocessError):
            pass  # Lock file inválido ou processo não existe

    # Cria lock file com PID atual
    LOCK_FILE.write_text(str(os.getpid()))

def cleanup_lock():
    """Remove o lock file ao sair."""
    try:
        LOCK_FILE.unlink(missing_ok=True)
    except Exception:
        pass

def validate_config():
    """Valida configuração antes de iniciar."""
    if not TELEGRAM_TOKEN:
        print("ERRO: Variável de ambiente TELEGRAM_TOKEN não definida.")
        print("Define com: set TELEGRAM_TOKEN=seu_token")
        sys.exit(1)
    if not TELEGRAM_CHAT_ID:
        print("ERRO: Variável de ambiente TELEGRAM_CHAT_ID não definida.")
        print("Define com: set TELEGRAM_CHAT_ID=seu_chat_id")
        sys.exit(1)

validate_config()
bot = Bot(token=TELEGRAM_TOKEN)

def run_cmd(cmd):
    return subprocess.check_output(cmd, shell=True, text=True, encoding="utf-8", errors="ignore")

def get_wifi_info():
    try:
        output = run_cmd("netsh wlan show interfaces")
        if "disconnected" in output.lower():
            return None
        signal = re.search(r"Signal\s*:\s*(\d+)%", output)
        ssid = re.search(r"SSID\s*:\s*(.+)", output)
        return {
            "signal": int(signal.group(1)) if signal else None,
            "ssid": ssid.group(1).strip() if ssid else "Unknown"
        }
    except subprocess.SubprocessError as e:
        log(f"ERRO ao obter info Wi-Fi: {e}")
        return None

def ping_test():
    try:
        output = run_cmd(f"ping -n 1 {PING_HOST}")
        if "TTL=" in output:
            ms = re.search(r"time[=<]\s*(\d+)ms", output)
            return int(ms.group(1)) if ms else None
    except subprocess.SubprocessError:
        pass
    return None

def log(msg):
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    line = f"[{timestamp}] {msg}"
    print(line)
    with open(LOG_FILE, "a", encoding="utf-8") as f:
        f.write(line + "\n")

def notify(title, message):
    try:
        notification.notify(
            title=title,
            message=message,
            timeout=5
        )
    except Exception as e:
        log(f"ERRO notificação: {e}")

def save_history(timestamp, signal, ping):
    df = pd.DataFrame([[timestamp, signal, ping]], columns=["timestamp", "signal", "ping"])
    try:
        file_exists = CSV_FILE.exists()
        df.to_csv(CSV_FILE, mode="a", index=False, header=not file_exists)
    except PermissionError as e:
        log(f"ERRO ao guardar histórico (permissão negada): {e}")
    except Exception as e:
        log(f"ERRO ao guardar histórico: {e}")

def plot_history(df):
    plt.figure(figsize=(10,5))
    plt.plot(df["timestamp"], df["signal"], label="Signal (%)", color="blue")
    plt.plot(df["timestamp"], df["ping"], label="Ping (ms)", color="green")
    plt.xlabel("Time")
    plt.ylabel("Value")
    plt.title("Wi-Fi Signal & Ping History")
    plt.legend()
    plt.xticks(rotation=45)
    plt.tight_layout()

    buf = BytesIO()
    plt.savefig(buf, format='png')
    plt.close()
    buf.seek(0)
    return buf

async def send_telegram_summary_async():
    try:
        if not CSV_FILE.exists():
            await bot.send_message(chat_id=TELEGRAM_CHAT_ID, text="Resumo diário: sem dados de Wi-Fi hoje.")
            log("Resumo Telegram enviado (sem dados)")
            return

        df = pd.read_csv(CSV_FILE, parse_dates=["timestamp"])
        if df.empty:
            await bot.send_message(chat_id=TELEGRAM_CHAT_ID, text="Resumo diário: sem dados de Wi-Fi hoje.")
            log("Resumo Telegram enviado (sem dados)")
            return

        avg_signal = df["signal"].dropna().mean()
        avg_ping = df["ping"].dropna().mean()
        drops = df["signal"].lt(MIN_SIGNAL_OK).sum()
        losses = df["ping"].isna().sum()

        summary_text = (
            f"📊 Resumo diário Wi-Fi\n"
            f"Average Signal: {avg_signal:.1f}%\n"
            f"Average Ping: {avg_ping:.1f}ms\n"
            f"Signal Drops (<{MIN_SIGNAL_OK}%): {drops}\n"
            f"Lost Pings: {losses}\n"
        )

        img_buf = plot_history(df)
        await bot.send_message(chat_id=TELEGRAM_CHAT_ID, text=summary_text)
        await bot.send_photo(chat_id=TELEGRAM_CHAT_ID, photo=img_buf)
        log("Resumo Telegram enviado com sucesso")
    except Exception as e:
        log(f"ERRO ao enviar resumo Telegram: {e}")

def send_telegram_summary():
    asyncio.run(send_telegram_summary_async())

# ----------- MONITOR LOOP -----------
if __name__ == "__main__":
    import atexit

    check_single_instance()
    atexit.register(cleanup_lock)

    last_online = True
    last_signal = None
    last_summary_day = None

    log("Wi-Fi monitor started with Telegram summaries")

    while True:
        timestamp = datetime.now()
        wifi = get_wifi_info()

        if not wifi:
            if last_online:
                msg = "Wi-Fi disconnected!"
                log("ERROR | " + msg)
                notify("Wi-Fi Alert", msg)
            last_online = False
            save_history(timestamp, None, None)
        else:
            ping = ping_test()
            signal = wifi["signal"]

            if ping is None:
                msg = "No internet connectivity"
                if last_online:
                    log("ERROR | " + msg)
                    notify("Wi-Fi Alert", msg)
                last_online = False
                save_history(timestamp, signal, None)
            else:
                if not last_online:
                    msg = f"Connection restored ({ping}ms)"
                    log("RECOVERED | " + msg)
                    notify("Wi-Fi Alert", msg)

                if last_signal and signal < MIN_SIGNAL_OK and signal < last_signal:
                    msg = f"Signal dropped to {signal}%"
                    log("WARNING | " + msg)
                    notify("Wi-Fi Alert", msg)

                log(f"OK | SSID: {wifi['ssid']} | Signal: {signal}% | Ping: {ping}ms")
                save_history(timestamp, signal, ping)
                last_online = True
                last_signal = signal

        # Enviar resumo diário apenas uma vez por dia
        if timestamp.hour == SUMMARY_HOUR and last_summary_day != timestamp.date():
            send_telegram_summary()
            last_summary_day = timestamp.date()

        time.sleep(CHECK_INTERVAL)
