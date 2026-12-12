---
trigger: always_on
description: Padrão de redimensionamento de caixas de texto (<textarea>) sem botões de expandir/recuar.
---

# Redimensionamento de Caixas de Texto (`<textarea>`)

- **Nunca** adicione botões de "Expandir texto", "Reduzir texto", "Recuar texto" ou similares para alterar a altura de `<textarea>`.
- **Sempre** use o redimensionamento direto pelo canto inferior direito (alça com os tracinhos diagonais para puxar e expandir):
  - No desktop: `resize: vertical` nativo do `<textarea>`.
  - Em mobile / telas touch (`@media (max-width: 700px), (pointer: coarse)`): use o padrão `.textarea-wrap` + `.textarea-corner-handle` (com o SVG de dois tracinhos diagonais e drag por `pointerdown`/`pointermove`), como implementado em `portal/templates/edit.html` e `portal/static/astro_map.js`.
