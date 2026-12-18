# Registro de verificação — arquitetura modular, responsividade e Render

**Datas:** 16 e 17/12/2026. **Aplicação:** 1.9.0 (mesma versão). **Ambiente:** Python 3.13.5, Node 22.16.0, Linux; bancos temporários. Os resultados são de software, não de segurança clínica. Não houve publicação em conta Render ou acesso à instância Vercel/Railway.

## Evidências executadas

| Verificação | Resultado | Evidência |
|---|---|---|
| Suíte original de backend | 36/36 aprovados | `evidencias/testes-backend.log` |
| Suíte complementar original | 50/50 aprovados | `evidencias/testes-complementares.log` |
| Smoke test em modo produção | Aprovado | `qa/smoke_render.py`; `evidencias/teste-render-local.log` |
| Sintaxe de módulos JS | 27/27 analisados sem erro | `evidencias/sintaxe-frontend.log` |
| Sintaxe de CSS | 680 regras verificadas, sem erro de análise | `evidencias/sintaxe-css.log` |
| Inventário e comparação binária | 100 entradas, 23 pares (18 graves, 3 moderados, 2 contraindicados), 5 regras de condições, 0 regras clínicas aprovadas; arquivos do motor, dados, PDF, validadores e suítes preservados | `evidencias/inventario.log` |
| Navegação visual em Chromium local | Não executada: ambiente bloqueou URL local por política administrativa (`ERR_BLOCKED_BY_ADMINISTRATOR`) | `evidencias/navegador.log` |
| Render remoto, HTTPS e PDF via navegador publicado | Pendente; depende de implantação em conta do autor | `DEPLOY_RENDER.md` |

As duas suítes originais foram executadas antes e depois das alterações responsivas, com 86 aprovações nas duas execuções. Após a reorganização arquitetural de 17/12/2026, as 36 verificações de backend, as 50 complementares e o smoke test foram novamente executados e aprovados. A refatoração moveu código do ponto de entrada para os módulos `app/interfaces/`, `app/application/` e `app/infrastructure/`, mantendo as regras de domínio, o frontend e os dados farmacológicos idênticos ao pacote 1.9.0 anterior. As evidências novas estão nos arquivos `evidencias/arquitetura-*.log`. Os testes extras não são somados à contagem histórica de 86. O smoke test usa HTTP local e verifica a presença de `Secure`, `HttpOnly` e `SameSite=Lax` no cookie; simula seu envio no nível HTTP. Verifica também a ausência da conta demo em banco novo de produção, arquivos estáticos, cadastro/login, 100 medicamentos, criação de paciente, bloqueio 409 e gravação autorizada, histórico, PDF válido em nível estrutural e persistência do mesmo arquivo em reinicialização local. Não prova persistência do plano gratuito nem funcionamento do download via proxy HTTPS.

## Rastreabilidade resumida com Apêndice A

| Requisito | Evidência / situação |
|---|---|
| RF-01 a RF-04 | Testes de cadastro, login, isolamento, cadastro/edição/validação de ficha e estado de alergia; smoke de produção. |
| RF-05 a RF-12 | Catálogo e busca, limite/duplicação, validação das apresentações, conversões e dispensação; testes originais e código da interface preservado. Interações de teclado e mouse requerem teste visual. |
| RF-13 a RF-22 | Testes originais de análise, alergias, condições, interação, bloqueio 409, revisão e triagem numérica sem indicação. Invalidação e revisão visual precisam de teste interativo. |
| RF-23 a RF-24 | Testes de gravação, versão, isolamento e PDF; smoke em produção local com PDF autenticado. Exportação no Render publicado pendente. |
| RNF-01 | Implementação de layout responsivo e verificação de sintaxe/estrutura, mas teste visual não executado neste ambiente. |
| RNF-02 e RNF-06 | Mensagens, severidades e avisos originais mantidos; revisão visual pendente. |
| RNF-03 a RNF-05 | Testes originais de validação, autorização e registros; cookies seguros em produção local. Persistência remota depende do plano/disco. Não equivale a auditoria completa de segurança. |
| RNF-07 | Execução local e smoke test reproduzidos. |

## Checklist de aceitação no navegador (a executar)

Use dados fictícios e realize em Chrome/Edge/Firefox, no celular e no computador. Registre data, URL, resolução e captura sem dados reais. Sugestões de tamanhos: 360×640, 390×844, 768×1024, 1024×768, 1280×720 e 1440×900.

| ID | Procedimento | Resultado esperado |
|---|---|---|
| UX-01 | Abra login/cadastro; redimensione e use Tab/Shift+Tab. | Layout se adapta sem moldura de celular em desktop; campos e botões visíveis; foco perceptível. Demo só aparece localmente. |
| UX-02 | Entre, percorra painel, pacientes, detalhes, edição, alertas, histórico, perfil; redimensione. | Menu inferior mobile, lateral desktop (900 px+); mesmas rotas e sem rolagem horizontal. |
| UX-03 | Cadastre paciente simulado e edite a ficha; teste pesquisa. | Dados acessíveis à conta, edição refletida e ficha consultável. |
| UX-04 | Execute cenários CA-02, CA-03 e CA-08 do Apêndice A. | Contador, limite, quantidade/dispensação, justificativa e análise automática preservados. |
| UX-05 | Reproduza AD-01, AD-02, AD-13, PE-14 e PE-15 do Apêndice B, usando apenas dados simulados. | Triagem/alertas, revisão, bloqueios e estado de avaliação mantidos; não confundir ausência de alerta com segurança. |
| UX-06 | Altere quantidade ou indicação depois da análise. | Confirmação volta a depender de análise válida; risco grave continua impeditivo. |
| UX-07 | Em 1180 px+, percorra prescrição extensa com vários itens e abra detalhes de alertas. | Composição e painel de segurança lado a lado; controles alcançáveis por rolagem; modal/toast visíveis. |
| UX-08 | Confirme caso acadêmico permitido, abra histórico e baixe PDF pelo modal e pelo histórico. | HTTP 200, PDF legível, aviso acadêmico e dados correspondentes; sem expor prescrição de outra conta. |
| UX-09 | Saia e tente abrir rota protegida/URL de PDF novamente. | Sessão invalidada e acesso negado. |
| DEP-01 | Publique no Render, consulte `/api/health`, confirme versão e repita UX-01 a UX-09. | API e estáticos no mesmo HTTPS; sessão e download funcionam. |
| DEP-02 | Somente com disco persistente: registre paciente fictício, reinicie serviço e consulte histórico. | Registros mantidos no caminho montado. No gratuito não se exige preservação. |

A matriz é um plano para execução e não representa aprovação de UX/DEP. Não foi realizada nova avaliação com participantes; as notas históricas da monografia não foram alteradas.

## Delimitações da arquitetura em camadas

A arquitetura adotada é **monólito modular em camadas**, com separação real dos casos de uso de prescrição e da persistência SQLite. Não se declara adoção integral de Clean Architecture, DDD ou MVC. Outras operações históricas permanecem centralizadas no adaptador HTTP para preservar compatibilidade. Essa limitação é explicitada no diagrama e texto da seção 3.3 da monografia.

A reorganização não aumenta a versão: `APP_VERSION` permanece `1.9.0`, assim como `SCHEMA_VERSION` e `RULE_VERSION`. Não houve modificação das regras clínicas ou dos arquivos do frontend. A homologação remota do Render e a validação visual interativa continuam pendentes.
