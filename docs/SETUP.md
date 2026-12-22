# Setup

## 1. Ambiente
```bash
./scripts/setup.sh
source .venv/bin/activate
```
O WeasyPrint precisa de Pango no sistema (`apt install libpango-1.0-0 libpangoft2-1.0-0`).

## 2. Chave do Gemini
Gere em https://aistudio.google.com/apikey e coloque em `GEMINI_API_KEY` no `.env`.

## 3. Credenciais do Google Drive (`credentials.json`)
1. No [Google Cloud Console](https://console.cloud.google.com/), crie ou escolha um projeto.
2. Em **APIs e serviços > Biblioteca**, ative a **Google Drive API**.
3. Em **Tela de consentimento OAuth**, configure como "Externo" e adicione seu e-mail como usuário de teste.
4. Em **Credenciais > Criar credenciais > ID do cliente OAuth**, escolha **App para computador**.
5. Baixe o JSON, salve como `credentials.json` na raiz (já está no `.gitignore`).

Na primeira execução o navegador abre para o consentimento e o `token.json` é gerado.
O escopo usado é somente leitura (`drive.readonly`).

## Segurança
`.env`, `credentials.json` e `token.json` nunca devem ser commitados.
