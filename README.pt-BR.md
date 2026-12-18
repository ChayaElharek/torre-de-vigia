# torre-de-vigia

Lab pessoal de DevSecOps: um servidor Debian endurecido e descrito como código, com uma API em container e um pipeline que bloqueia vulnerabilidades. A segurança entra em cada etapa desde o início, e não como acréscimo no final.

[English version](README.md)

## Objetivo

Praticar, em um ambiente controlado, o ciclo completo: proteger o host, reproduzi-lo com infraestrutura como código, rodar uma aplicação em containers endurecidos e verificar tudo automaticamente a cada push. Cada decisão relevante tem o trade-off registrado neste documento.

## Arquitetura

```mermaid
flowchart LR
    C["Cliente"] -->|"HTTPS 8443"| N["Nginx sem root"]
    subgraph VM["VM Debian 13: SSH por chave, nftables, fail2ban"]
        N --> A["API FastAPI sem root"]
    end
    GH["GitHub Actions"] -.-> S["gitleaks, ansible-lint, trivy"]
```

Somente o proxy é publicado. A API não tem porta exposta no host e só é alcançável pela rede interna do Compose.

## Estrutura do repositório

```
.
├── ansible/             # hardening do host (roles: ssh, firewall, fail2ban, updates)
├── app/                 # API FastAPI e Dockerfile em dois estágios
├── proxy/               # configuração do Nginx
├── scripts/             # scan-image.sh (Trivy), usado localmente e no CI
├── compose.yaml
└── .github/workflows/   # pipeline de segurança
```

## Camadas e decisões

### Host (Ansible)

| Camada | Configuração | Motivo |
|---|---|---|
| SSH | somente chave; sem senha; sem login de `root` | elimina ataque de força bruta por senha |
| Firewall (nftables) | entrada em política `drop`; libera apenas SSH e o necessário | superfície de ataque mínima |
| fail2ban | jail do `sshd` lendo o journal do systemd | camada extra contra tentativas repetidas |
| Atualizações | `unattended-upgrades` | correções de segurança aplicadas sem intervenção |

Decisões e trade-offs:

- **`delete table` em vez de `flush ruleset`.** O `flush ruleset` apaga todas as regras da máquina, inclusive a NAT criada pelo Docker. Recriar só a tabela do firewall preserva as demais.
- **Recarregar o firewall, não reiniciá-lo.** No Debian, parar o serviço executa um `flush ruleset`. O handler do Ansible usa `reload` para não derrubar a rede dos containers.
- **Regras de `forward` mínimas.** Só as bridges do Docker e o tráfego com DNAT de portas publicadas passam. O trade-off é que os containers podem alcançar a internet e falar entre redes Docker diferentes.
- **Idempotência.** Uma segunda execução do playbook resulta em `changed=0`. O `ansible-lint` roda no perfil `production`.

### Aplicação

- Container sem `root`, sistema de arquivos somente leitura, `cap_drop: ALL`, `no-new-privileges` e limite de memória.
- Build em dois estágios: as dependências são instaladas no primeiro, e a imagem final não contém o `pip`. Isso removeu falhas conhecidas embutidas no próprio instalador.
- A API só é acessível pelo proxy, que roda com a imagem `nginx-unprivileged`.

### Pipeline (GitHub Actions)

| Job | Ferramenta | Verifica |
|---|---|---|
| `gitleaks` | Gitleaks | segredos nos commits de cada push |
| `ansible-lint` | ansible-lint | boas práticas nos playbooks e roles |
| `image-scan` | Trivy | vulnerabilidades HIGH e CRITICAL com correção disponível |

O token do workflow tem permissão somente de leitura. O `image-scan` usa o mesmo `scripts/scan-image.sh` que roda localmente, e o job falha quando há achados.

## Verificação das travas

As travas do pipeline foram testadas com falhas intencionais em um branch descartável, apagado depois e nunca mesclado no `main`. Cada job falhou pelo motivo esperado:

| Job | Falha introduzida | Resultado |
|---|---|---|
| `gitleaks` | Um arquivo com uma chave falsa no formato de chave de acesso de nuvem | Falhou: a regra `aws-access-token` apontou o arquivo |
| `ansible-lint` | Uma tarefa sem nome e com um `command` que nunca informa mudança | Falhou: `name[missing]` e `no-changed-when` |
| `image-scan` | Uma versão antiga e vulnerável de uma biblioteca HTTP fixada nas dependências | Falhou: o Trivy listou vulnerabilidades HIGH ou CRITICAL com correção disponível |

Um pipeline que nunca ficou vermelho não prova nada, e por isso este teste existe. A chave era falsa e nenhuma credencial real foi envolvida. O `gitleaks` escaneia os commits de cada push, então não reanalisa o histórico antigo a cada execução.

## Reforço do proxy

O proxy Nginx encerra o TLS e limita abusos antes de as requisições chegarem à API.

- Somente TLS 1.2 e 1.3, na porta 8443. A porta 8080 apenas redireciona para HTTPS. Para acessar pelo host, adicione um port forward NAT do VirtualBox para a 8443, ao lado do da 8080.
- Certificado autoassinado gerado por `scripts/gen-cert.sh`. É de uso exclusivo do laboratório: criptografa o tráfego, mas não prova identidade. A chave privada fica em `certs/`, ignorada pelo git, e é montada somente leitura no container.
- Limite de requisições por endereço de cliente (10 por segundo, rajada de 20) e limite de conexões. O excesso recebe HTTP 429. Atrás do NAT do VirtualBox, todas as requisições têm a mesma origem, então o limite é efetivamente global neste cenário.
- Limites de tamanho e de tempo das requisições, versão do servidor oculta e headers de segurança (`X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`, `Content-Security-Policy`). O HSTS não foi habilitado de propósito: com certificado autoassinado, ele prenderia o navegador a um host não confiável.
- As portas publicadas dos containers são encaminhadas pelo Docker (DNAT) pela chain `forward`, então as regras `input` do nftables não as filtram.

## Limitações conhecidas

- **Uma única VM:** não simula rede entre servidores nem alta disponibilidade.
- **Sem autenticação na API:** qualquer cliente que alcance o proxy chama os endpoints. O certificado do proxy é autoassinado, então o TLS dá criptografia, mas não identidade verificada.
- **`apt-get upgrade` no Dockerfile é temporário:** corrige CVEs que a imagem base ainda não incorporou, mas torna o build menos reprodutível. Deve sair quando a base for atualizada.
- **Ações do GitHub fixadas por tag**, e não pelo hash do commit.
- **Saída (`output`) liberada no firewall:** simplifica o uso, mas não impede um processo comprometido de se conectar para fora.
- **Grupo `docker` equivale a `root` no host.** Aceitável em um lab, não em produção, onde se usa Docker rootless ou acesso restrito.
- **fail2ban atrás de NAT:** todas as conexões parecem vir do mesmo IP, então um bloqueio afeta todos os acessos.
- **O scan encontra apenas falhas já conhecidas.** Ele não substitui revisão de código nem teste da aplicação.

## Como reproduzir

Pré-requisito: uma VM Debian 13 com SSH, um usuário comum com `sudo` e a sua chave pública já instalada. Esse bootstrap é manual, porque o Ansible não cria o primeiro acesso.

```bash
# 1. Hardening do host (desativa o login por senha: instale a chave antes)
cd ansible
ansible-playbook hardening.yml --ask-become-pass

# 2. Aplicação
cd ..
bash scripts/gen-cert.sh
docker compose up -d --build
curl -sk https://localhost:8443/health

# 3. Scan da imagem
./scripts/scan-image.sh
```

## Próximos passos

- Autenticação e autorização na API.
- Segunda VM em rede interna para estudar redes e detecção.
- Logs centralizados e alertas.
- Fixar as ações do pipeline por hash e automatizar atualizações com Dependabot.
