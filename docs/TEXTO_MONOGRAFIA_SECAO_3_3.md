# Texto para substituir a descrição da arquitetura na seção 3.3 da monografia

**Substituir a partir de “A arquitetura do DoseSafe adota...” até a referência à Figura 2 pelo texto abaixo.** As afirmações refletem a estrutura modular implementada no código-fonte, sem mudança da versão 1.9.0.

A arquitetura do DoseSafe 1.9.0 segue o modelo cliente-servidor e é implementada como um monólito modular organizado em camadas. Essa organização foi adotada por permitir a separação de responsabilidades entre interface, tratamento das requisições, execução dos casos de uso, regras de negócio e persistência, sem acrescentar a complexidade operacional de múltiplos serviços. A camada de apresentação utiliza React e CSS responsivo, disponibilizando a mesma aplicação a navegadores em dispositivos móveis e computadores. A camada de interface HTTP, localizada em `app/interfaces/http.py`, recebe as solicitações, verifica o acesso às operações protegidas e disponibiliza os recursos estáticos e as respostas da API.

Na camada de aplicação, o módulo `app/application/prescriptions.py` coordena os casos de uso de triagem preliminar, análise e confirmação das prescrições simuladas. As verificações de interações medicamentosas, alergias, condições clínicas e parâmetros posológicos permanecem nos módulos `analysis.py`, `clinical_rules.py`, `dose_reference_screening.py` e `validators.py`, que concentram as regras e validações utilizadas pelo sistema. Na infraestrutura, `app/infrastructure/sqlite_store.py` é responsável pela inicialização e manutenção do banco SQLite, enquanto `app/infrastructure/prescription_repository.py` reúne as operações de persistência e autorização relacionadas ao registro das prescrições. O catálogo e as regras de referência farmacológica são mantidos em arquivos JSON locais, conforme o escopo acadêmico do protótipo.

O arquivo `server.py` permanece como ponto de entrada e responsável pela inicialização e composição desses módulos, conservando a execução e os contratos da API. A separação foi aplicada de maneira incremental, sobretudo ao fluxo de prescrição, enquanto algumas operações auxiliares permanecem integradas ao módulo HTTP. Essa decisão permitiu melhorar a organização e a rastreabilidade da implementação sem modificar as funcionalidades, as regras farmacológicas, o esquema do banco de dados ou a versão 1.9.0. A Figura 2 apresenta a organização lógica dos componentes, e a seção 7 do documento de requisitos (Apêndice A) complementa a descrição tecnológica.

**Legenda sugerida para a figura:** Figura 2 – Arquitetura cliente-servidor do DoseSafe 1.9.0 organizada como monólito modular em camadas.

**Fonte:** elaboração própria, com base no código-fonte do DoseSafe 1.9.0 (2026).

**Recomposição da Figura 2:** insira `docs/figura_2_arquitetura.png` no Word, ou use o diagrama Mermaid disponível em `docs/ARQUITETURA.md`, que identifica apresentação, interface HTTP, aplicação, regras de domínio, infraestrutura SQLite, base JSON e geração de PDF. Não reutilize a figura antiga se ela deixar de representar a arquitetura implementada.

**Histórico de hospedagem:** o parágrafo posterior que menciona Vercel e Railway pode permanecer como relato histórico; não substitua por afirmação de que o Render já está hospedando o sistema antes de confirmar efetivamente a publicação.
