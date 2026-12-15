# open-minutes web

The hosted, fully client-side front end for [open-minutes](https://github.com/hanjie941/open-minutes), served at
<https://minutes.mrjacklee.com>.

- **Demo mode** (`/demo`) runs a bundled one-minute fictional meeting through the real engine. No key is needed.
- **Bring your own key** (`/app`) transcribes your recording with OpenAI or Gemini and writes minutes with OpenAI,
  Anthropic or Gemini. Requests go straight from the browser to the provider. The app has no API routes, and keys
  live in memory (or, if you opt in, in this tab's `sessionStorage`).

## Develop

```bash
cd web
npm ci
npm run dev          # http://localhost:3000
npm test             # vitest: engine, glossary, Markdown parser, docx, prompts, retry/pool
npm run typecheck
npm run build && npm start
```

Requires Node 20.9 or newer.

### Layout

| Path | What |
|------|------|
| `src/lib/engine/` | Pure TypeScript port of the CLI pipeline (segments, folding, rebasing, merging, speaker map, cuts, clips, glossary) |
| `src/lib/markdown/` | Small Markdown-to-blocks parser used by the `.docx` export |
| `src/lib/export/` | `.docx` builder (`docx` package) and download helpers |
| `src/lib/providers/` | Browser clients for OpenAI, Anthropic and Gemini, with retry/backoff and a concurrency pool |
| `src/lib/audio/` | Duration probe, 16 kHz mono resample and WAV encoder for chunked uploads |
| `src/components/workspace/` | Four-step workspace shared by the demo and live modes |
| `src/demo/` | Demo fixtures copied from `examples/demo` |
| `src/app/brand-tokens.css` | Shared mrjacklee.com brand tokens (zinc palette, light and dark), copied verbatim from the private monorepo |

Styling follows mrjacklee.com: Geist and Geist Mono, the zinc palette, rounded cards and pill buttons. `globals.css`
maps the brand tokens to semantic Tailwind colours (`bg-page`, `bg-surface`, `text-fg`, `border-line`, `bg-primary`,
and so on), so components switch between light and dark through `data-theme` on `<html>` without per-class `dark:`
variants. The theme follows the system setting until the visitor uses the header toggle. To pick up changes to the
shared tokens, replace `brand-tokens.css` with the new copy.

`src/lib/resources.generated.ts` and `src/demo/content.generated.ts` mirror the Python package's prompt and template
and the demo assets. After changing any of those files, regenerate them with:

```bash
npm run sync-resources
```

## Deploy to Vercel

1. In Vercel, choose **Add New → Project** and import `hanjie941/open-minutes`.
2. Set **Root Directory** to `web`. The framework preset is detected as **Next.js**; keep the default build settings.
3. Deploy. No environment variables are needed.
4. Under **Settings → Domains**, add `minutes.mrjacklee.com`. At your DNS provider, create a `CNAME` record for
   `minutes` that points to `cname.vercel-dns.com`, then wait for Vercel to verify it and issue the certificate.

Security headers, including a CSP that only allows `connect-src` to the three provider APIs, are set in
`next.config.ts`.
