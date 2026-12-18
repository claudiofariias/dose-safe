# Arquitetura do DoseSafe — versão 1.9.0 (inalterada)

## Decisão arquitetural

O DoseSafe é uma **aplicação cliente-servidor implementada como monólito modular organizado em camadas**. A interface React e a API Python são publicadas no mesmo serviço HTTP; o servidor coordena o processamento e utiliza SQLite para os dados transacionais e arquivos JSON como base de conhecimento farmacológico. Essa opção mantém a simplicidade de execução local e no Render sem criar serviços ou dependências externas desnecessárias.

Esta é uma **modularização incremental do código existente**, não uma migração de tecnologia. A separação completa está implementada nos casos de uso centrais de prescrição; alguns endpoints de autenticação, pacientes e administração continuam executando consultas SQL diretamente no adaptador HTTP, preservados para reduzir riscos de regressão. Portanto, **não** se afirma implementação integral de Clean Architecture, DDD ou MVC.

## Figura sugerida para a monografia

A versão pronta para inserir no Word é `docs/figura_2_arquitetura.png` (1363 × 1110 px). O arquivo-fonte editável é `docs/figura_2_arquitetura.dot` e há uma cópia vetorial `docs/figura_2_arquitetura.svg`. A figura destaca o fluxo principal de prescrição; os acessos diretos legados ao banco são mostrados na versão Mermaid abaixo.


```mermaid
flowchart TD
    UI["Apresentação<br/>React + CSS responsivo<br/>frontend/dist/"]
    HTTP["Interface HTTP<br/>app/interfaces/http.py"]
    UC["Camada de aplicação<br/>app/application/prescriptions.py"]
    DOM["Regras de domínio e validações<br/>analysis.py · clinical_rules.py<br/>dose_reference_screening.py · validators.py"]
    DB["Persistência SQLite<br/>app/infrastructure/sqlite_store.py<br/>app/infrastructure/prescription_repository.py"]
    JSON["Base de conhecimento JSON<br/>catálogo · interações · condições"]
    PDF["PDF acadêmico<br/>receipt_pdf.py"]
    UI -->|"HTTP/JSON"| HTTP
    HTTP -->|"Casos de uso de prescrição"| UC
    UC --> DOM
    UC --> DB
    HTTP -.->|"Rotas legadas: autenticação, pacientes, administração"| DB
    DOM --> JSON
    DB -->|"Carga inicial de catálogo/interações"| JSON
    HTTP --> PDF
```

**Fonte:** elaboração própria, com base na estrutura do código-fonte do DoseSafe 1.9.0 (2026). A seta tracejada representa endpoints ainda integrados ao adaptador HTTP, sem prometer separação integral inexistente.

## Responsabilidades e rastreabilidade

| Camada / componente | Arquivos reais | Responsabilidade |
|---|---|---|
| Apresentação | `frontend/dist/index.html`, `frontend/dist/js/`, `styles.css`, `responsive.css` | Interface de usuários, pacientes, prescrições, alertas e histórico; mesmo comportamento no celular e no computador. |
| Entrada HTTP | `app/interfaces/http.py` | Recepção de requisições, sessões, autorização de acesso, resposta JSON, arquivos estáticos e PDF; endpoints anteriores mantidos. |
| Aplicação | `app/application/prescriptions.py` | Casos de uso `screen_prescription`, `analyze_draft`, `save_prescription`; coordenação de validações e bloqueios antes de persistir. |
| Domínio / validações | `analysis.py`, `clinical_rules.py`, `dose_reference_screening.py`, `validators.py`, `security.py` | Regras existentes de interações, alergias, condições clínicas, referências posológicas e validação de entradas. Não foram modificadas nesta reorganização. |
| Infraestrutura / acesso a dados | `app/infrastructure/sqlite_store.py`, `app/infrastructure/prescription_repository.py` | Criação e migração idempotente do SQLite; acesso a pacientes para autorização; escrita atômica de prescrições com histórico e snapshots. |
| Base farmacológica | `catalog_100.json`, `interaction_examples.json`, `condition_rules.json`, `anvisa/regras_clinicas.json` | Dados locais da aplicação acadêmica, com cobertura limitada. Nenhuma regra farmacológica foi acrescentada ou alterada. |
| Documentos | `receipt_pdf.py` | PDF acadêmico, com geração a partir do histórico persistido. |
| Configuração / composição | `server.py`, `config.py`, `render.yaml` | `server.py` injeta provedores de conexão e ambiente no adaptador HTTP, inicializa o banco e abre o servidor; preserva a execução `python3 server.py` e imports legados. |

## Fluxo de nova prescrição

1. A página React envia dados de paciente e medicamentos à mesma origem pela API HTTP.
2. `app/interfaces/http.py` autentica a requisição e chama o caso de uso correspondente em `app/application/prescriptions.py`.
3. O caso de uso valida os itens, verifica acesso ao paciente e executa as **mesmas regras 1.9.0** do motor existente.
4. A triagem ocorre antes da posologia quando aplicável; na análise final, riscos graves ou contraindicações impedem a gravação, inclusive se o cliente informar `reviewed=true`. Alertas leves e moderados exigem revisão explícita.
5. Quando permitido, o repositório `app/infrastructure/prescription_repository.py` grava a prescrição no SQLite em transação, preservando itens, alertas, avaliações e snapshot do paciente.
6. Histórico e PDF continuam disponíveis nas rotas antigas, sob controle de acesso autenticado. Esses endpoints permanecem no adaptador HTTP durante esta etapa de refatoração.

## Invariantes preservadas

- **Versão da aplicação:** `APP_VERSION = "1.9.0"` em `config.py`, sem incremento; não há nova versão funcional.
- **Tecnologias:** React + CSS, Python padrão, SQLite e JSON, sem novos frameworks ou dependências em produção.
- **Entrada de execução:** `python3 server.py`, tanto localmente quanto no Render.
- **Contratos HTTP:** caminhos, métodos e respostas esperadas da API existentes são mantidos; 18 condições de caminho exato permanecem na camada HTTP, além das rotas dinâmicas.
- **Motor e dados clínicos:** arquivos Python das regras e arquivos JSON farmacológicos preservados byte a byte em relação ao pacote anterior.
- **Interface:** o frontend responsivo anterior permanece idêntico; a reorganização afeta os módulos internos do Python.
- **Banco:** `SCHEMA_VERSION = "1"`; as migrações idempotentes e a estrutura das tabelas não foram alteradas.
- **Regra de segurança:** o servidor continua reavaliando os riscos no momento da confirmação; não depende exclusivamente da interface.

## Modelo de dados

O modelo conceitual da monografia descreve usuários, pacientes, prescrições, sessões, auditoria e eventos manuais de adesão. As tabelas físicas existentes são `users`, `sessions`, `patients`, `medications`, `interactions`, `prescriptions`, `adherence_events`, `audit`. Itens e resultados da prescrição são armazenados em colunas JSON dentro do SQLite. A base farmacológica é composta por arquivos JSON locais e registros inicializados no banco. O módulo legado de adesão continua disponível por rota interna, mas não há monitoramento automático, lembretes ou portal do paciente.

## Implantação e restrições

`render.yaml` oferece um serviço Python único: o backend serve os estáticos React e a API na mesma origem, simplificando cookies e rotas. A configuração gratuita usa um sistema de arquivos efêmero: **dados SQLite não estão garantidos após reinicializações ou novas publicações**. A persistência exige disco apropriado e configuração correspondente, descrita em `docs/DEPLOY_RENDER.md`. Não se afirma que o Render já tenha sido publicado ou homologado remotamente.

## Verificação

Executar a partir da pasta do projeto:

```bash
python3 -m unittest discover -s tests -q
python3 -m unittest discover -s anvisa -p 'test_*.py' -q
python3 qa/smoke_render.py
```

As 86 verificações originais são de **software**, não de segurança ou eficácia clínica. Os resultados e os testes ainda pendentes estão descritos em `docs/VALIDACAO.md` e `docs/evidencias/`.
