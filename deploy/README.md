# Deploy no Raspberry Pi 3

Guia rápido para migrar o **Livro dos FIEIS** para o Raspberry Pi 3 e atualizar o aplicativo remotamente a partir do seu PC (inclusive usando o Antigravity localmente).

## 1. Preparação inicial no Raspberry Pi (feito 1 vez)

```bash
# Clonar o repositório do GitHub
git clone <URL_DO_SEU_REPOSITORIO> ~/diario-fieis
cd ~/diario-fieis

# Criar ambiente virtual e instalar dependências
python3 -m venv .venv
.venv/bin/pip install --upgrade pip
.venv/bin/pip install -e .

# Criar configuração local (.env)
cp .env.example .env
# Edite .env para definir APP_PASSWORD e SESSION_SECRET se for expor pela internet
```

> Se o `Pillow` precisar compilar no Pi, instale antes: `sudo apt install -y libjpeg-dev zlib1g-dev`.

## 2. Copiar o banco já populado (do PC para o Pi)

A partir do seu PC (muito mais rápido do que rodar o seed do Open Opus no Pi 3):

```bash
ssh pi@raspberrypi "mkdir -p ~/diario-fieis/data/uploads"
scp data/diario.db pi@raspberrypi:~/diario-fieis/data/diario.db
```

## 3. Instalar o serviço `systemd`

No Raspberry Pi (ajuste `User`, `Group` e os caminhos em `deploy/diario-fieis.service` se o usuário não for `pi`):

```bash
sudo cp ~/diario-fieis/deploy/diario-fieis.service /etc/systemd/system/diario-fieis.service
sudo systemctl daemon-reload
sudo systemctl enable --now diario-fieis
sudo systemctl status diario-fieis
```

Para permitir que o `deploy.sh` reinicie **apenas** esse serviço sem pedir senha do `sudo`:

```bash
echo "pi ALL=(ALL) NOPASSWD: /bin/systemctl restart diario-fieis" | sudo tee /etc/sudoers.d/diario-fieis
sudo chmod 440 /etc/sudoers.d/diario-fieis
```

## 4. Acesso remoto seguro (Celular + Deploy pelo PC)

- **Tailscale (recomendado):** instale no Pi, no seu PC e nos celulares. Para habilitar HTTPS (necessário para PWA e câmera):
  ```bash
  sudo tailscale serve --bg http://127.0.0.1:8000
  ```
- **Cloudflare Tunnel (alternativa sem VPN no celular):** aponte o túnel para `http://127.0.0.1:8000` e defina `APP_PASSWORD` + `SESSION_SECRET` no `.env`.

## 5. Deploy remoto no dia a dia (a partir deste PC)

Configure sua chave SSH (`ssh-copy-id pi@raspberrypi`) e, opcionalmente, crie `.deploy.env` na raiz deste projeto (ignorado pelo Git):

```bash
PI_HOST=pi@raspberrypi
PI_DIR=~/diario-fieis
PI_SERVICE=diario-fieis
```

Depois de editar e testar localmente aqui no PC:

```bash
git add -A && git commit -m "Descrição da mudança"
./deploy/deploy.sh
```

O script envia o commit para o GitHub, faz `git pull` no Pi, atualiza dependências se `pyproject.toml` mudou, reinicia o `systemd` e verifica `/api/health`.

## 6. Backup automático diário (`cron`)

No Raspberry Pi, abra `crontab -e` e adicione (ex.: todo dia às 03:30):

```cron
30 3 * * * /home/pi/diario-fieis/.venv/bin/python /home/pi/diario-fieis/deploy/backup.py --include-uploads --keep 14
```

Para enviar os backups automaticamente para o Google Drive, basta encadear um `rclone sync /home/pi/diario-fieis/backups gdrive:backup-diario-fieis`.
