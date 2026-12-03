# Como ler os nomes estranhos da fatura

A fatura não mostra o nome da loja como você conhece. Ela mostra o **descritor**: um prefixo da empresa que processou o pagamento e um pedaço do nome do vendedor. Use esta tabela para dizer à pessoa quem cobrou de verdade. Se não tiver certeza, diga "provavelmente" e sugira procurar o nome no e-mail ou no app do banco.

| Começo da descrição | O que costuma ser |
|---|---|
| `PG *`, `PAG*`, `PAGSEGURO*` | Venda feita pela maquininha ou link do PagBank (PagSeguro). O nome depois do `*` é o vendedor. |
| `MP *`, `MERCADOPAGO*`, `MERCADOLIVRE*` | Compra paga pelo Mercado Pago ou no Mercado Livre. |
| `EBN*`, `EBANX*` | Compra em site estrangeiro pago em reais (apps, jogos, lojas da Ásia). Costuma ter IOF. |
| `PAYPAL *` | Pagamento pelo PayPal. O nome depois do `*` é o vendedor. |
| `IFD*`, `IFOOD*` | Pedido no iFood. |
| `UBER*`, `UBER *TRIP`, `UBER *EATS` | Corrida ou pedido no Uber / Uber Eats. |
| `99*`, `99APP`, `99 FOOD` | Corrida ou pedido na 99. |
| `GOOGLE *`, `GOOGLE PLAY` | Assinatura ou compra na conta Google (YouTube, armazenamento, apps, jogos). |
| `APPLE.COM/BILL`, `APPLE.COM/BR` | Assinatura ou compra na conta Apple (iCloud, apps, Apple Music). |
| `AMAZON`, `AMZN`, `AMAZONPRIME` | Compra ou assinatura na Amazon (Prime, Kindle, Audible). |
| `NETFLIX.COM`, `SPOTIFY`, `DISNEY`, `MAX`, `GLOBOPLAY`, `DEEZER` | Streaming de vídeo ou música. |
| `HTM*`, `HOTMART*` | Curso ou produto digital vendido pela Hotmart. |
| `KIWIFY*`, `EDUZZ*`, `MONETIZZE*` | Curso ou produto digital. |
| `SHOPEE`, `ALIEXPRESS`, `SHEIN`, `TEMU` | Lojas online, muitas vezes do exterior. |
| `SUMUP*`, `STONE*`, `CIELO*`, `GETNET*`, `REDE*`, `SAFRAPAY*`, `TON*`, `INFINITEPAY*` | Maquininha. O nome depois é o comércio (às vezes cortado). |
| `DL*`, `DLO*`, `DLOCAL*` | Serviço estrangeiro cobrado em reais por intermediário (apps, jogos, assinaturas). |
| `IOF`, `IOF COMPRA INTERNACIONAL` | Imposto de compra em moeda estrangeira ou site estrangeiro. |
| `ANUIDADE`, `TARIFA`, `AVAL EMERG CREDITO` | Cobranças do próprio cartão. |
| `ENCARGOS`, `JUROS`, `MULTA`, `MORA` | Custo de atraso, rotativo ou parcelamento da fatura. |
| `PARC=`, `PARC 02/06`, `02/06` | Parcela 2 de 6. |

Dicas para a pessoa:
- Descrição cortada é normal: a fatura limita o tamanho do nome.
- A cidade no fim (ex.: `SAO PAULO BR`) é a do vendedor ou da processadora, não onde a pessoa comprou.
- Se nem o descritor nem o valor lembrarem nada, é caso para contestar (veja `assets/mensagens.md`).
