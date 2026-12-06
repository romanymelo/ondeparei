# App instalável no celular (PWA)

## Por quê
O dono quer instalar o OndeParei na tela inicial do celular (Android e iPhone), com ícone e abrindo em tela cheia.

## Escopo
- `manifest.webmanifest` (nome, cores do tema escuro, `display: standalone`, `start_url: /`), servido em `/manifest.webmanifest` com `application/manifest+json`.
- Ícones PNG gerados do `favicon.svg` (barrinha âmbar "onde parei"): 192 e 512 ("any"), 512 "maskable" (fundo cheio) e `apple-touch-icon` 180.
- Tags no `base.html`: `rel="manifest"`, `rel="apple-touch-icon"`, `apple-mobile-web-app-title`.
- O manifest não passa pela resolução de sessão (como os arquivos estáticos).

## Fora do escopo (decisão minha, a confirmar)
- Modo offline e service worker: exigiriam JavaScript próprio (o projeto só abre exceção ao HTMX) e o app depende da internet de qualquer forma.
- Notificações, atalhos e capturas de tela na loja.

## Como instalar
- Android (Chrome): menu ⋮ → "Instalar app" (ou "Adicionar à tela inicial").
- iPhone (Safari): Compartilhar → "Adicionar à Tela de Início". Precisa ser o Safari.

## Como desfazer
Reverter o commit: o site volta a ser só uma página.

## Testes
Rota do manifest (tipo, campos, ícones listados existem), PNGs com as dimensões certas, tags no HTML, manifest sem chamar o serviço de contas.
