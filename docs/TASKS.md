# Lista de Tarefas (TASKS) - Photo Buck Bebê

Este documento serve como backlog e guia de implementação para o projeto **Photo Buck Bebê**. O projeto está estruturado em Épicos e Tarefas (Tasks).

## Épico 1: Setup e Infraestrutura

### T-001: Inicializar repositório e estrutura do projeto
- **Descrição**: Criar a estrutura inicial de pastas e arquivos do projeto Python, configurando `.gitignore` e `pyproject.toml` (ou similar) para gerenciamento.
- **Critérios de Aceite**: 
  - Estrutura de diretórios criada (`src/`, `tests/`, `docs/`, `config/`).
  - `.gitignore` básico para Python adicionado.
  - Repositório Git inicializado.
- **Dependências**: Nenhuma
- **Estimativa**: P
- **Labels**: `setup`

### T-002: Configurar ambiente virtual e dependências
- **Descrição**: Configurar o ambiente virtual e definir as bibliotecas necessárias no `requirements.txt` ou `Pipfile`.
- **Critérios de Aceite**:
  - Ambiente virtual pode ser criado via script ou instrução clara.
  - Dependências base listadas (ex: google-api-python-client, google-auth-httplib2, google-auth-oauthlib, pillow, reportlab/weasyprint, google-generativeai, pydantic).
- **Dependências**: T-001
- **Estimativa**: P
- **Labels**: `setup`

### T-003: Configurar variáveis de ambiente e credenciais Google
- **Descrição**: Criar o modelo `.env.example` e documentar como configurar as credenciais do Google Cloud e chave do Gemini.
- **Critérios de Aceite**:
  - Arquivo `.env.example` criado com todas as variáveis necessárias.
  - Instruções de como gerar o `credentials.json` no GCP.
  - Código base para carregamento do `.env` (usando `python-dotenv`).
- **Dependências**: T-001
- **Estimativa**: P
- **Labels**: `setup`, `config`

### T-004: Configurar OAuth2 para Google Drive API
- **Descrição**: Implementar o fluxo base de autenticação OAuth2 do Google para permitir acesso ao Drive.
- **Critérios de Aceite**:
  - Script/função de autenticação que gera o arquivo `token.pickle` (ou `token.json`).
  - O fluxo deve abrir o navegador para consentimento do usuário.
- **Dependências**: T-003
- **Estimativa**: M
- **Labels**: `setup`, `api`

### T-005: Criar estrutura de logging e tratamento de erros
- **Descrição**: Configurar um sistema de logging robusto (console e arquivo) e definir exceções customizadas do projeto.
- **Critérios de Aceite**:
  - Configuração centralizada de logs (`logging.basicConfig` ou via dicionário).
  - Logs formatados com timestamp, nível e mensagem.
  - Tratamento de exceções base do projeto (ex: `GoogleDriveError`, `GeminiError`, `PDFGenerationError`).
- **Dependências**: T-001
- **Estimativa**: M
- **Labels**: `setup`, `backend`

## Épico 2: Conector Google Drive

### T-006: Implementar autenticação OAuth2 com Google Drive
- **Descrição**: Encapsular a lógica da T-004 em uma classe gerenciadora do Google Drive.
- **Critérios de Aceite**:
  - Classe `DriveConnector` ou similar.
  - Método para validar e renovar token automaticamente.
- **Dependências**: T-004
- **Estimativa**: P
- **Labels**: `backend`, `api`

### T-007: Implementar listagem de imagens em pasta do Drive
- **Descrição**: Criar método para listar todos os arquivos de uma pasta específica no Drive, usando o ID da pasta.
- **Critérios de Aceite**:
  - Método retorna lista de arquivos (ID, nome, mimeType).
  - Suporte para paginação se houver muitos arquivos.
- **Dependências**: T-006
- **Estimativa**: M
- **Labels**: `backend`, `api`

### T-008: Implementar download de imagens com barra de progresso
- **Descrição**: Criar lógica para baixar as imagens listadas para um diretório local temporário, exibindo progresso.
- **Critérios de Aceite**:
  - Uso de bibliotecas como `tqdm` para barra de progresso.
  - Tratamento de falhas de download (retry).
- **Dependências**: T-007
- **Estimativa**: M
- **Labels**: `backend`, `api`

### T-009: Implementar cache local de imagens já baixadas
- **Descrição**: Evitar download redundante verificando se o arquivo (por ID ou hash) já existe no cache local.
- **Critérios de Aceite**:
  - Verifica existência local antes do download.
  - Opção para forçar re-download (`--force-download`).
- **Dependências**: T-008
- **Estimativa**: P
- **Labels**: `backend`

### T-010: Implementar filtro de tipos de arquivo
- **Descrição**: Assegurar que apenas arquivos suportados (JPEG, PNG, HEIC) sejam listados/baixados.
- **Critérios de Aceite**:
  - Filtro via query na API do Drive (`mimeType contains 'image/'`).
  - Filtro adicional no cliente para ignorar formatos não suportados.
  - Conversão básica de HEIC para JPG (opcional/desejável para compatibilidade com PDF).
- **Dependências**: T-007
- **Estimativa**: M
- **Labels**: `backend`

## Épico 3: Extração de Metadados

### T-011: Implementar extração de metadados EXIF
- **Descrição**: Ler os dados EXIF das imagens baixadas para extrair data original, dados da câmera e GPS.
- **Critérios de Aceite**:
  - Utilização da biblioteca `Pillow` ou `exifread`.
  - Função que retorna dicionário de metadados extraídos.
- **Dependências**: T-008
- **Estimativa**: M
- **Labels**: `backend`

### T-012: Implementar fallback para data
- **Descrição**: Caso o EXIF não tenha data, usar a data de modificação/criação do Drive ou parsear o nome do arquivo (ex: `IMG_20230510...`).
- **Critérios de Aceite**:
  - Heurística sequencial: EXIF > Nome do Arquivo > Data do Drive.
  - Log avisando quando fallback foi usado.
- **Dependências**: T-011
- **Estimativa**: M
- **Labels**: `backend`

### T-013: Implementar normalização e validação de datas
- **Descrição**: Padronizar as datas extraídas em objetos `datetime` confiáveis e com timezone UTC.
- **Critérios de Aceite**:
  - Todas as datas no formato ISO ou `datetime` de Python.
  - Remoção de datas inválidas (ex: 01/01/1970).
- **Dependências**: T-012
- **Estimativa**: P
- **Labels**: `backend`

### T-014: Implementar extração de coordenadas GPS e resolução de localização
- **Descrição**: Extrair dados de latitude e longitude do EXIF e usar reverse geocoding (opcional) para nome da cidade.
- **Critérios de Aceite**:
  - GPS convertido para decimal.
  - Se configurado, API de Geocoding retorna nome local (ex: "São Paulo, SP").
- **Dependências**: T-011
- **Estimativa**: G
- **Labels**: `backend`, `api`

### T-015: Criar modelo de dados ImageMetadata
- **Descrição**: Definir uma classe (Pydantic ou Dataclass) para padronizar a passagem de informações da imagem pelo sistema.
- **Critérios de Aceite**:
  - Classe com campos estritos (id, path, data_hora, local, formato, etc).
  - Validações de tipo aplicadas.
- **Dependências**: T-011
- **Estimativa**: P
- **Labels**: `backend`, `docs`

## Épico 4: Análise com Gemini

### T-016: Implementar cliente Gemini com retry e rate limiting
- **Descrição**: Configurar conexão com a API do Google Gemini com resiliência.
- **Critérios de Aceite**:
  - Classe `GeminiAnalyzer`.
  - Tratamento de erro 429 (Too Many Requests) com backoff exponencial.
- **Dependências**: T-003
- **Estimativa**: M
- **Labels**: `ai`, `api`

### T-017: Implementar análise de imagem individual
- **Descrição**: Enviar a imagem para o Gemini e pedir para descrever o cenário, humor, e elementos principais.
- **Critérios de Aceite**:
  - Prompt estruturado em JSON para saída previsível.
  - Campos de saída: descrição visual, contexto percebido.
- **Dependências**: T-016, T-015
- **Estimativa**: M
- **Labels**: `ai`

### T-018: Implementar detecção de marcos do bebê
- **Descrição**: Pedir ao Gemini para identificar se a foto representa um marco (ex: dormindo, sorrindo, comendo, primeiros passos).
- **Critérios de Aceite**:
  - Prompt com lista de marcos conhecidos para classificar.
  - Retorno booleano ou string do marco identificado.
- **Dependências**: T-017
- **Estimativa**: M
- **Labels**: `ai`

### T-019: Implementar estimativa de idade do bebê por imagem
- **Descrição**: Com base na data de nascimento (configuração) e data da foto, calcular a idade exata (meses/semanas). Pedir pro Gemini estimar também caso não tenha data.
- **Critérios de Aceite**:
  - Função que calcula diferença de datas e formata (ex: "3 meses e 2 semanas").
- **Dependências**: T-013, T-017
- **Estimativa**: P
- **Labels**: `backend`, `ai`

### T-020: Implementar geração de legendas afetivas/poéticas
- **Descrição**: Usar o Gemini para gerar uma legenda curta, bonita e focada em memórias afetivas para a foto.
- **Critérios de Aceite**:
  - Legenda não excede 150 caracteres.
  - Tom adequado e poético, em português brasileiro.
- **Dependências**: T-017
- **Estimativa**: M
- **Labels**: `ai`

### T-021: Implementar sugestão de agrupamento temático
- **Descrição**: Baseado nas análises, o Gemini agrupa fotos similares ("Dia no Parque", "Mêsversário").
- **Critérios de Aceite**:
  - Processamento em lote das análises individuais para gerar tags/grupos.
- **Dependências**: T-017
- **Estimativa**: G
- **Labels**: `ai`

### T-022: Implementar geração de texto de seção/capítulo
- **Descrição**: Gerar um parágrafo introdutório para abrir cada mês ou capítulo do álbum, sintetizando os eventos.
- **Critérios de Aceite**:
  - Contexto de todas as fotos do mês enviado ao prompt.
  - Retorno de 1 a 2 parágrafos narrativos.
- **Dependências**: T-021
- **Estimativa**: M
- **Labels**: `ai`

## Épico 5: Timeline Builder

### T-023: Implementar ordenação cronológica das imagens
- **Descrição**: Criar um componente que recebe todas as instâncias de `ImageMetadata` e ordena precisamente por data/hora.
- **Critérios de Aceite**:
  - Lista de objetos ordenada.
  - Tratamento de empates de horário.
- **Dependências**: T-015
- **Estimativa**: P
- **Labels**: `backend`

### T-024: Implementar agrupamento por período
- **Descrição**: Dividir a timeline ordenada em blocos (semanas, meses, eventos especiais).
- **Critérios de Aceite**:
  - Retorno de estrutura de dicionário `{'Mês 1': [fotos...], 'Mês 2': [fotos...]}`.
- **Dependências**: T-023
- **Estimativa**: M
- **Labels**: `backend`

### T-025: Implementar seleção automática de melhores fotos
- **Descrição**: Se houver muitas fotos no mesmo dia, filtrar usando a qualidade avaliada pelo Gemini e evitar duplicatas quase idênticas.
- **Critérios de Aceite**:
  - Limite configurável de fotos por página/período.
  - Lógica de descarte de fotos borradas ou similares.
- **Dependências**: T-024, T-017
- **Estimativa**: G
- **Labels**: `backend`, `ai`

### T-026: Implementar detecção de seções/capítulos do álbum
- **Descrição**: Estruturar a hierarquia final do documento: Capa -> Intro -> Mês 1 -> Fotos -> Mês 2...
- **Critérios de Aceite**:
  - Criação de uma árvore de objetos representando a estrutura do álbum.
- **Dependências**: T-024
- **Estimativa**: M
- **Labels**: `backend`

### T-027: Implementar modelo Album com estrutura completa
- **Descrição**: Consolidar tudo em uma classe `Album` (que contém Capítulos, que contêm Páginas, que contêm Fotos e Legendas).
- **Critérios de Aceite**:
  - Modelos pydantic detalhados para a estrutura final, prontos para a engine de PDF.
- **Dependências**: T-026
- **Estimativa**: M
- **Labels**: `backend`, `docs`

## Épico 6: Geração de PDF

### T-028: Implementar engine de layout base
- **Descrição**: Configurar biblioteca de PDF (WeasyPrint sugerido por facilitar com HTML/CSS, ou ReportLab) e estruturar folhas de estilo padrão.
- **Critérios de Aceite**:
  - Função base capaz de renderizar "Hello World" em PDF com tamanhos personalizados (ex: A4 ou Álbum Quadrado 30x30).
  - Gerenciamento de margens e fontes.
- **Dependências**: T-002
- **Estimativa**: M
- **Labels**: `pdf`

### T-029: Implementar template de capa do álbum
- **Descrição**: Criar o layout da capa com título, subtítulo e foto destaque.
- **Critérios de Aceite**:
  - Design limpo e atraente.
  - Título dinâmico (nome do bebê).
- **Dependências**: T-028
- **Estimativa**: M
- **Labels**: `pdf`, `ui`

### T-030: Implementar template de página com 1 foto hero
- **Descrição**: Layout para uma foto que ocupa página inteira com legenda sobreposta ou embaixo.
- **Critérios de Aceite**:
  - Foto não distorce (aspect ratio mantido).
  - Espaço para legenda.
- **Dependências**: T-028
- **Estimativa**: M
- **Labels**: `pdf`, `ui`

### T-031: Implementar template de página com 2 fotos lado a lado
- **Descrição**: Layout para 2 fotos menores com texto.
- **Critérios de Aceite**:
  - Espaçamento correto entre as fotos.
- **Dependências**: T-028
- **Estimativa**: M
- **Labels**: `pdf`, `ui`

### T-032: Implementar template de página grid (4+ fotos)
- **Descrição**: Layout tipo mosaico para múltiplas fotos do mesmo evento.
- **Critérios de Aceite**:
  - Grid simétrico ou masonry layout básico.
- **Dependências**: T-028
- **Estimativa**: G
- **Labels**: `pdf`, `ui`

### T-033: Implementar separadores de seção/capítulo
- **Descrição**: Páginas de transição com cor de fundo, título do mês/capítulo e texto gerado pela T-022.
- **Critérios de Aceite**:
  - Design que marque bem a passagem do tempo.
- **Dependências**: T-028
- **Estimativa**: M
- **Labels**: `pdf`, `ui`

### T-034: Implementar página de timeline visual
- **Descrição**: Uma página especial opcional tipo "infográfico" com a linha do tempo dos principais marcos.
- **Critérios de Aceite**:
  - Lista cronológica estilizada.
- **Dependências**: T-028, T-018
- **Estimativa**: G
- **Labels**: `pdf`, `ui`

### T-035: Implementar contracapa
- **Descrição**: Última página de encerramento do álbum.
- **Critérios de Aceite**:
  - Design simples, com data de geração.
- **Dependências**: T-028
- **Estimativa**: P
- **Labels**: `pdf`, `ui`

### T-036: Integrar todos os templates no pipeline de geração
- **Descrição**: O engine lê o modelo `Album` (T-027) e aplica iterativamente os templates corretos com base no conteúdo.
- **Critérios de Aceite**:
  - PDF único gerado contendo todas as páginas na ordem certa, com paginação correta.
- **Dependências**: T-027, T-029 a T-035
- **Estimativa**: G
- **Labels**: `pdf`

## Épico 7: CLI e Integração

### T-037: Implementar CLI
- **Descrição**: Criar a interface de linha de comando para o usuário iniciar o projeto (`python main.py build --folder-id XXX`).
- **Critérios de Aceite**:
  - Uso de `argparse` ou `click`.
  - Comandos para `auth`, `download`, `build`.
- **Dependências**: T-005
- **Estimativa**: M
- **Labels**: `setup`, `cli`

### T-038: Implementar pipeline completo
- **Descrição**: Unir todos os épicos (Drive -> Metadata -> Gemini -> Timeline -> PDF) no script principal.
- **Critérios de Aceite**:
  - Execução fim a fim flui sem erros não tratados.
  - Passagem correta de dados de um módulo para o outro.
- **Dependências**: T-010, T-015, T-022, T-027, T-036
- **Estimativa**: G
- **Labels**: `backend`, `cli`

### T-039: Implementar modo de preview
- **Descrição**: Flag `--preview` que processa apenas 10 fotos para gerar um PDF rápido de teste.
- **Critérios de Aceite**:
  - Pula processamento massivo, corta pipeline cedo.
- **Dependências**: T-038
- **Estimativa**: M
- **Labels**: `backend`, `cli`

### T-040: Implementar configuração via YAML/JSON
- **Descrição**: Arquivo `config.yaml` onde o usuário define Nome do Bebê, Data de Nascimento, Paleta de Cores, Título, etc.
- **Critérios de Aceite**:
  - Classe de configuração que lê o arquivo.
  - Dados do config sendo aplicados no PDF e Prompts.
- **Dependências**: Nenhuma
- **Estimativa**: M
- **Labels**: `setup`, `config`

## Épico 8: Testes e Qualidade

### T-041: Testes unitários do metadata_extractor
- **Descrição**: Escrever testes para extração de EXIF, parsing de datas e fallbacks usando `pytest`.
- **Critérios de Aceite**:
  - Cobertura maior que 80% no módulo de metadados.
  - Mocks para arquivos de imagem.
- **Dependências**: T-015
- **Estimativa**: M
- **Labels**: `tests`

### T-042: Testes unitários do timeline_builder
- **Descrição**: Testar ordenação, agrupamento e descarte de duplicatas sem usar API externa.
- **Critérios de Aceite**:
  - Casos de teste complexos de timeline resolvidos.
- **Dependências**: T-027
- **Estimativa**: M
- **Labels**: `tests`

### T-043: Testes de integração do pipeline completo
- **Descrição**: Testar a comunicação entre os módulos internos usando dados em mock.
- **Critérios de Aceite**:
  - Teste que instancia o builder, usa mocks de Gemini e Drive, e tenta gerar objeto do PDF.
- **Dependências**: T-038
- **Estimativa**: G
- **Labels**: `tests`

### T-044: Teste E2E com pasta de exemplo no Drive
- **Descrição**: Criar um script de teste end-to-end real em uma pasta de testes contendo poucas imagens.
- **Critérios de Aceite**:
  - Script que roda no CI/CD ou manualmente gerando um PDF válido.
- **Dependências**: T-038
- **Estimativa**: G
- **Labels**: `tests`

### T-045: Documentação do README.md com instruções de uso
- **Descrição**: Documentar como o usuário (ou desenvolvedor) usa o sistema do zero.
- **Critérios de Aceite**:
  - Guia de Setup, Guia de Google API, Guia do Gemini, e Comandos de Execução.
- **Dependências**: T-038
- **Estimativa**: M
- **Labels**: `docs`
