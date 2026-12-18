# Publicação do Dose Safe 1.9.0 no Render

## Estratégia escolhida

Um único Web Service Python serve o frontend React estático **e** a API `/api/*` no mesmo domínio HTTPS. Nenhum build npm, CORS adicional, URL de backend no JavaScript ou alteração do SQLite é necessária. A aplicação não depende mais do proxy Railway. O serviço usa `PORT` fornecido pelo Render e escuta em `0.0.0.0`.

## Opção A — demonstração no plano gratuito (configuração incluída)

1. Extraia o ZIP. Envie os arquivos da pasta `dose-safe/` para a raiz do repositório GitHub. Se atualizar o repositório existente, preserve seu `.git` local e remova `frontend/dist/vercel.json` antigo (continha a URL Railway). Não envie bancos de dados, senhas, monografia ou dados de pacientes ao repositório público.
2. Abra <https://dashboard.render.com/>. Selecione **New > Blueprint** e conecte o repositório/branch com `render.yaml` na raiz. Confira o plano `free` e o nome proposto `dose-safe` (pode ser necessário escolher outro nome).
3. Preencha as variáveis secretas solicitadas: `DOSE_SAFE_ADMIN_EMAIL` (seu e-mail de administrador) e `DOSE_SAFE_ADMIN_PASSWORD` (senha única e forte, pelo menos 12 caracteres). Não use as senhas demonstrativas, nem cole segredos no GitHub.
4. Confirme a criação. Quando o serviço estiver disponível, copie a URL HTTPS fornecida pelo Render. Abra `https://<seu-servico>.onrender.com/api/health`: deve retornar `ok: true`, `app_version: "1.9.0"`, `schema_version: "1"` e `demo_mode: false`.
5. Abra a raiz do mesmo endereço para login/cadastro. O ambiente publicado começa sem pacientes fictícios; crie apenas registros simulados. Use conta comum para os testes de usuário. Execute o roteiro de aceitação publicado em `VALIDACAO.md`, inclusive a exportação do PDF.

Alternativa manual: **New > Web Service**, escolha Python, raiz do repositório vazia (a raiz), plano gratuito, Build Command `python -m compileall -q server.py config.py common.py security.py validators.py analysis.py clinical_rules.py dose_reference_screening.py receipt_pdf.py errors.py`, Start Command `python -u server.py`, Health Check Path `/api/health`. Use as variáveis de `render.yaml` e configure os dois segredos no painel. A versão Python é fixada por `.python-version` (3.13.5, versão usada nos testes desta revisão).

**Limitação importante do gratuito:** armazenamento local efêmero. O banco `data/dose_safe.db` pode ser perdido ao reiniciar, suspender ou publicar novamente. Não use essa modalidade para registros que precisem ser mantidos. O primeiro acesso após inatividade pode demorar pela inicialização do serviço. Não há migração automática do antigo Railway; o ZIP não possui o banco anterior.

## Opção B — SQLite persistente (plano pago)

Se for necessário conservar dados entre reinicializações/deploys, use um Web Service pago com disco persistente. Confirme preço e plano no painel antes de contratar. No Blueprint, substitua `plan: free` pelo plano pago escolhido (por exemplo, `0.5c-512mb`), adicione `disk` no mesmo nível de `healthCheckPath` e modifique o valor de `DOSE_SAFE_DB_PATH`:

```yaml
    plan: 0.5c-512mb
    disk:
      name: dosesafe-data
      mountPath: /var/data
      sizeGB: 1
```

```yaml
      - key: DOSE_SAFE_DB_PATH
        value: /var/data/dose_safe.db
```

Mantenha somente uma instância do servidor SQLite, não escale horizontalmente. Crie backups consistentes via SQLite (API `Connection.backup` ou cópia com serviço parado) e teste restauração. Configurar o disco depois de iniciar com o banco efêmero não migra automaticamente o arquivo; faça backup antes. Nunca publique o banco em GitHub. Se o banco antigo existir, restaure somente após verificar credenciais, propriedade e integridade, e de preferência use um banco limpo para apresentação. Em particular, **não reutilize banco local demonstrativo em produção**: as contas com senhas públicas já existentes não são automaticamente removidas pelo inicializador.

## Opção C — manter o endereço Vercel do frontend (opcional)

A configuração principal não depende da Vercel. Se quiser manter o endereço histórico, publique o backend no Render primeiro. Copie `docs/deploy/vercel.example.json` para `frontend/dist/vercel.json` e substitua `https://SEU-SERVICO.onrender.com` pela URL HTTPS real do novo serviço. No projeto Vercel, mantenha Root Directory `frontend/dist`, sem framework e sem build, Output Directory `.`. Republique e teste `/api/health`, login, logout e PDF **no domínio da Vercel**, pois o proxy precisa encaminhar cookies e o download. Não habilite CORS indiscriminadamente; os caminhos do frontend permanecem relativos. Esta alternativa não foi testada remotamente e não é necessária para a implantação única.

## Verificação e manutenção

- Em **Logs**, confira `Dose Safe 1.9.0` e ausência de erros de inicialização; se faltar configuração, revise segredos e caminho de banco. O administrador é criado apenas quando a tabela de usuários está vazia: mudar a variável de senha depois não altera uma conta existente.
- Se o PDF falhar, confirme sessão, ID e permissão do usuário; examine o HTTP (`200 application/pdf` é o esperado), `Content-Disposition` e os logs. O gerador usa a biblioteca padrão Python, sem wkhtmltopdf, Chromium, fontes externas ou serviço terceirizado. Não atribua a falha histórica do Railway a uma causa específica sem evidência.
- O ambiente de teste local emula o processo e a configuração do Render, mas não substitui teste HTTPS, proxy e armazenamento no serviço efetivamente contratado. A URL não foi criada nesta revisão, pois depende da sua conta e da escolha de plano.

Documentação oficial consultada em 16/12/2026: [Web Services](https://render.com/docs/web-services), [Blueprint YAML](https://render.com/docs/blueprint-spec), [Persistent Disks](https://render.com/docs/disks), [Free](https://render.com/docs/free), [Python Version](https://render.com/docs/python-version).
