# WiFi Monitor

Monitoriza a ligação Wi-Fi do Windows e envia resumos diários para o Telegram.

## Funcionalidades

- Monitorização contínua do sinal Wi-Fi e latência (ping)
- Notificações desktop quando a ligação falha ou é recuperada
- Alertas quando o sinal desce abaixo do limiar configurado
- Resumo diário enviado para o Telegram às 22:00 com gráfico
- Proteção contra múltiplas instâncias em execução
- Logs detalhados de todos os eventos

## Estrutura

```
WifiMon/
├── app.py                 # Código principal
├── launcher.pyw           # Launcher para Task Scheduler
├── wifi_env/              # Ambiente virtual Python
├── wifi_history.csv       # Histórico de medições
├── wifi_monitor.log       # Logs de eventos
└── wifi_monitor.lock      # Lock file (criado em runtime)
```

## Instalação

1. Cria o ambiente virtual:
```cmd
python -m venv wifi_env
wifi_env\Scripts\activate
pip install pandas matplotlib plyer python-telegram-bot
```

2. Configura as credenciais no `launcher.pyw`:
```python
os.environ["TELEGRAM_TOKEN"] = "seu_token"
os.environ["TELEGRAM_CHAT_ID"] = "seu_chat_id"
```

## Configuração

Edita `app.py` para ajustar:

| Parâmetro | Default | Descrição |
|-----------|---------|-----------|
| `PING_HOST` | 8.8.8.8 | Host para teste de conectividade |
| `CHECK_INTERVAL` | 5 | Segundos entre verificações |
| `MIN_SIGNAL_OK` | 50 | Sinal mínimo aceitável (%) |
| `SUMMARY_HOUR` | 22 | Hora do resumo diário |

## Execução Manual

```cmd
set TELEGRAM_TOKEN=seu_token
set TELEGRAM_CHAT_ID=seu_chat_id
wifi_env\Scripts\python.exe app.py
```

## Execução Automática (Task Scheduler)

Configura uma tarefa agendada no Windows:

| Campo | Valor |
|-------|-------|
| **Programa/script** | `C:\DEV\WifiMon\wifi_env\Scripts\pythonw.exe` |
| **Argumentos** | `C:\DEV\WifiMon\launcher.pyw` |
| **Iniciar em** | `C:\DEV\WifiMon` |

**Trigger:** Ao iniciar sessão ou ao arrancar o computador

**Definições recomendadas:**
- Executar quer o utilizador tenha sessão iniciada ou não
- Não parar a tarefa se for executada durante mais de X tempo
- Desmarcar "Iniciar apenas se ligado à corrente"

## Logs

Os eventos são registados em `wifi_monitor.log`:

```
[2026-01-30 11:16:21] Wi-Fi monitor started with Telegram summaries
[2026-01-30 11:16:21] OK | SSID: WIFICASA | Signal: 82% | Ping: 15ms
[2026-01-30 11:16:26] ERROR | No internet connectivity
[2026-01-30 11:16:32] RECOVERED | Connection restored (23ms)
[2026-01-30 22:00:00] Resumo Telegram enviado com sucesso
```

## Resumo Telegram

Às 22:00 é enviado automaticamente:
- Sinal médio do dia
- Ping médio
- Número de quedas de sinal
- Número de pings perdidos
- Gráfico com histórico do dia
