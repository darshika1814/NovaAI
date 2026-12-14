# Third-party files (bundled so the app does not depend on a CDN)

| File | Project | Version | License |
| --- | --- | --- | --- |
| marked.js | marked | 18.4.1 | MIT |
| purify.min.js | DOMPurify | 3.5.1 | MPL-2.0 OR Apache-2.0 |
| highlight.min.js, github.min.css | highlight.js | 11.12.0 | BSD-3-Clause |

To update: `npm install marked dompurify @highlightjs/cdn-assets` in a scratch folder and copy
`marked/lib/marked.umd.js`, `dompurify/dist/purify.min.js`, `@highlightjs/cdn-assets/highlight.min.js`
and `@highlightjs/cdn-assets/styles/github.min.css` over these files.
