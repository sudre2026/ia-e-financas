# Nº 01 · Raio-X da fatura

Um **consultor e educador financeiro** dentro do Claude ou do ChatGPT. Você manda de 1 a 12 faturas do cartão (texto, PDF, print ou CSV) e recebe:

- **as contas feitas por um script**, não "de cabeça": a soma é conferida com o total da fatura;
- **para onde foi o dinheiro**, por categoria, com a média dos meses;
- **assinaturas que se repetem**, com alerta de **cobrança em dobro**, **aumento de preço** e **teste grátis que virou cobrança**;
- **tradução dos nomes estranhos** da fatura (PG*, MP*, EBN*, IFD*, PAYPAL*...);
- **parcelas** e a **fatura fantasma**: quanto das próximas 6 faturas já está comprometido antes de qualquer compra nova;
- **simulação do pagamento mínimo**, com os juros da sua fatura e o teto da Lei 14.690/2023;
- **índice de saúde da fatura**, de 0 a 100, com os motivos;
- **plano de ação** com **mensagens prontas** para contestar cobrança, cancelar assinatura e pedir isenção de anuidade;
- um **painel visual** para abrir no navegador.

Veja o teste com uma pessoa fictícia (3 meses de fatura): [`exemplo/resultado-do-teste.md`](exemplo/resultado-do-teste.md) e o painel [`exemplo/painel-ana.html`](exemplo/painel-ana.html).

## No Claude (claude.ai)
1. Baixe o arquivo [`raio-x-da-fatura.zip`](raio-x-da-fatura.zip).
2. No Claude, abra **Configurações → Recursos (Capabilities)**, confira que **Execução de código** está ligada e, em **Skills**, envie o .zip.
3. Numa conversa nova, escreva "faz o raio-x da minha fatura" e envie a fatura (ou várias).

## No ChatGPT
Abra [`chatgpt.txt`](chatgpt.txt) e siga o passo a passo do topo: dá para criar um GPT com os arquivos da habilidade (versão completa) ou só colar o texto numa conversa (versão rápida).

## O que tem na pasta
| Arquivo | Para quê |
|---|---|
| `SKILL.md` | as instruções do consultor |
| `scripts/raio_x.py` | as contas e o painel (Python, sem instalar nada) |
| `references/` | nomes da fatura, categorias, juros e regras do cartão |
| `assets/mensagens.md` | mensagens prontas para banco e empresas |
| `exemplo/` | faturas fictícias da Ana e o resultado |

> Antes de enviar a fatura, apague o seu nome, o número do cartão e o CPF. A IA não precisa deles.
