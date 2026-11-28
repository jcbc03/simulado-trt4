# Simulador TRT4 — Fundação Carlos Chagas (FCC)

App desktop/local, **offline-first**, para treino no formato das provas do TRT da 4ª Região (FCC): cronômetro por questão, mapa de desempenho e plano de nivelamento. A consulta ao Gemini é opcional; sem chave o app segue inteiro no modo local.

## Instalação completa (Windows)

1. Baixe/extraia o pacote `dist/SimuladorTRT4-Instalador.zip`
2. Execute **`instalar.bat`** (sem perguntas)
3. O instalador:
   - copia para `%LOCALAPPDATA%\SimuladorTRT4`
   - cria ambiente virtual e instala dependências
   - gera o banco de questões
   - cria o atalho **Simulador TRT4** na Área de Trabalho (e no Menu Iniciar)
   - abre o app no navegador

Desinstalar: `%LOCALAPPDATA%\SimuladorTRT4\desinstalar.bat`

Para gerar o ZIP de distribuição de novo:

```bash
powershell -ExecutionPolicy Bypass -File scripts/empacotar.ps1
```

## Desenvolvimento local

```bash
pip install -r requirements.txt
python -m modules.importar_questoes
streamlit run app.py
```

Ou duplo clique em `run.bat`. Abre em http://localhost:8600

## Formato FCC

- 60 questões no modo completo
- 30 Conhecimentos Gerais (peso 1)
- 30 Conhecimentos Específicos (peso 2)
- Tempo por questão + histórico em SQLite

## Login e cadastro

O app abre em uma tela de login. Cada pessoa tem seu próprio histórico, análise e plano de estudo.

- **Entrar** aceita usuário, telefone ou nome completo.
- **Criar conta** pede nome completo, telefone (DDD + número) e senha (mínimo 6 caracteres).
- Senhas são gravadas com **PBKDF2-HMAC-SHA256** (260 mil iterações + salt por usuário) — nunca em texto puro.
- Após 5 tentativas erradas o login fica bloqueado por 30 segundos.

### Recuperar senha

**Esqueci minha senha** (na tela de login) pede a conta e mostra a pergunta de segurança cadastrada.
Acertando a resposta, a pessoa define uma nova senha e já entra.

- A resposta é comparada sem diferenciar maiúsculas, acentos ou espaços extras.
- Também bloqueia 30 segundos após 5 respostas erradas.
- Contas sem pergunta de segurança não podem ser recuperadas sozinhas — é preciso cadastrar uma em **Meu perfil**.

### Meu perfil

Página na barra lateral com três abas:

- **Dados da conta** — nome, usuário, telefone, data de criação e último acesso.
- **Trocar senha** — exige a senha atual, confirma a nova e não aceita repetir a senha atual.
- **Pergunta de segurança** — cadastra ou substitui a pergunta usada na recuperação (exige a senha atual).

### Usuários de demonstração

Não são criados por padrão. Para popular o banco local com as 10 contas abaixo,
defina `SEED_DEMO_USERS=1` no `.env` (ou em `st.secrets`) e reinicie o app com a
tabela `usuarios` vazia. Senha de todos: `simulado123`. Resposta de segurança:
`rex`. Não ative isso em um app público — cada pessoa cria a própria conta na aba **Criar conta**.

| Usuário | Nome completo | Telefone |
| --- | --- | --- |
| `ana.souza` | Ana Beatriz Souza | (51) 99812-4477 |
| `bruno.lima` | Bruno Carvalho Lima | (51) 99745-2210 |
| `carla.mendes` | Carla Regina Mendes | (51) 99633-8801 |
| `diego.rocha` | Diego Fontana Rocha | (54) 99510-3344 |
| `elisa.prado` | Elisa Martins Prado | (51) 99422-7766 |
| `fabio.nunes` | Fábio Nunes Teixeira | (53) 99388-1199 |
| `gabriela.dias` | Gabriela Dias Moreira | (51) 99277-6622 |
| `heitor.vasques` | Heitor Vasques Almeida | (55) 99155-4040 |
| `isabel.freitas` | Isabel Freitas Cardoso | (51) 99044-9876 |
| `joao.pereira` | João Pedro Pereira | (51) 98933-5511 |

## Conteúdo das questões

O banco inclui **questões didáticas originais** no estilo de cobrança FCC/TRT4, classificadas por ano-referência (2022, 2015, 2011, 2006, 2009) e disciplina. Enunciados oficiais da FCC são protegidos por direitos autorais — use o importador para acrescentar um JSON próprio obtido legalmente.

## Inteligência artificial (opcional)

O simulado, a análise e o plano funcionam sem internet. Com uma chave gratuita do [Google AI Studio](https://aistudio.google.com/apikey), o modelo `gemini-3.5-flash` passa a:

- explicar o gabarito na tela de resultado do simulado
- comentar acerto e tempo na página Análise
- enriquecer o plano de 14 dias, sem mudar as prioridades já calculadas

Sem chave, sem o pacote `google-genai`, ou com `IA_ENABLED=0`, esses blocos mostram um texto local. A barra lateral indica qual dos dois modos está ativo.

1. Copie `.env.example` para `.env` na raiz do projeto (o `.env` não entra no Git).
2. Preencha `GOOGLE_API_KEY`. `GEMINI_API_KEY` também vale, se a primeira estiver vazia.
3. Deixe `GEMINI_MODEL=gemini-3.5-flash`. O `gemini-2.0-flash` foi encerrado em junho de 2026 e o app não o usa como padrão. Se o secret ainda for `gemini-2.5-flash` (404 para contas novas), a chamada tenta `gemini-3.5-flash`, `gemini-flash-latest` e `gemini-3.5-flash-lite`, e a barra lateral passa a mostrar o modelo que respondeu.
4. Reinicie o Streamlit (`streamlit run app.py` ou `run.bat`).

No Streamlit Community Cloud, coloque as mesmas chaves em **Advanced settings → Secrets** (nível raiz). O app lê `os.environ` e, se faltar, `st.secrets`.

Respostas iguais ficam em `ia_cache` no SQLite, para não repetir a mesma consulta.

## Publicar no Streamlit Community Cloud

O app precisa de Python, Streamlit e SQLite — não roda no GitHub Pages. No [Community Cloud](https://share.streamlit.io):

1. New app → repositório `jcbc03/simulado-trt4`, branch `main`, arquivo principal `app.py`.
2. Advanced settings: Python **3.12** (padrão da plataforma; 3.11+ também serve).
3. Secrets no nível raiz (viram variável de ambiente):

```toml
GOOGLE_API_KEY = "sua-chave"
GEMINI_MODEL = "gemini-3.5-flash"
```

Não defina `SEED_DEMO_USERS` (ou use `0`). Sem a chave da IA, o app cai no modo local. Cada pessoa cria a própria conta na aba **Criar conta**. O banco SQLite no Community Cloud é efêmero: histórico e contas podem sumir se o app for reiniciado ou redeployado.

## Estrutura

- `app.py` — interface Streamlit
- `modules/auth.py` — hash de senha, login, cadastro, recuperação e seed opcional de usuários demo
- `modules/config.py` — leitura de ambiente e `st.secrets`
- `modules/telas_auth.py` — telas de login, cadastro e recuperação de senha
- `modules/telas_perfil.py` — página Meu perfil (dados, senha e pergunta de segurança)
- `modules/ia_gemini.py` — Gemini opcional, cache e fallback local
- `modules/telas_ia.py` — status, correção, insights e plano na interface
- `modules/` — simulador, análise, plano, importação
- `data/schema.sql` — schema SQLite
- `.env.example` — modelo de chave da IA
- `docs/` — Passo 0 (skills/provas) e orientação dos subagentes

## Temas

Claro e escuro na barra lateral.
