# Photo Buck Bebê

CLI em Python que transforma uma pasta de fotos do Google Drive em um álbum PDF de bebê, com legendas, marcos e textos gerados pelo Gemini.

Pipeline: **Drive → metadados (EXIF) → Gemini → linha do tempo → PDF**.

## Uso rápido

```bash
./scripts/setup.sh && source .venv/bin/activate   # instala tudo
# preencha o .env e coloque o credentials.json (veja docs/SETUP.md)

photo-buck-babe auth                               # autoriza o Drive (1ª vez)
photo-buck-babe build --folder-id <ID_DA_PASTA> --name Helena --birth 2023-01-10
photo-buck-babe build --config album.yaml --preview   # teste rápido com 10 fotos
```

O ID da pasta é o trecho final da URL do Drive (`drive.google.com/drive/folders/<ID>`).

### Comandos

| Comando | O que faz |
|---|---|
| `auth` | Autoriza o acesso (somente leitura) ao Google Drive |
| `download FOLDER_ID` | Só baixa as fotos (`--dest`, `--force-download`) |
| `build` | Gera o PDF completo |

Opções do `build`: `--config`, `--folder-id`, `--name`, `--birth AAAA-MM-DD`, `--output`, `--theme`, `--page-size`, `--title`, `--max-images`, `--fonts-dir`, `--no-timeline`, `--preview`, `--force-download`, `--reanalyze`. Opções de linha de comando prevalecem sobre o arquivo de configuração.

- Temas: `pastel_blue`, `pastel_pink`, `pastel_green`, `cream` (cores personalizáveis no arquivo)
- Formatos: `a4`, `a4_landscape`, `square_30` (30x30 cm), `square_21`
- Exemplo de configuração: [`config/album.example.yaml`](config/album.example.yaml)

### Cache e custo

Fotos baixadas e análises do Gemini ficam em `cache/` (`CACHE_DIR`). Repetir o comando não baixa nem gasta quota de novo; use `--force-download` ou `--reanalyze` para refazer. As fotos são reduzidas e enviadas ao Gemini **sem EXIF/GPS**.

## Documentação

- Design: [docs/SDD.md](docs/SDD.md)
- Backlog: [docs/TASKS.md](docs/TASKS.md)
- Setup (Google Cloud e Gemini): [docs/SETUP.md](docs/SETUP.md)

## Desenvolvimento

```bash
pytest                                   # 130+ testes, sem rede
python scripts/make_sample_album.py exemplo.pdf pastel_pink a4   # PDF de exemplo
```

O WeasyPrint precisa do Pango instalado no sistema (veja docs/SETUP.md).

Status: Épicos 1 a 7 concluídos. Falta o Épico 8 (qualidade e documentação final).
