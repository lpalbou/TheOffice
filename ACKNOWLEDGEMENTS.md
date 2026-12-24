# Acknowledgements

- [AbstractCore](https://github.com/lpalbou/abstractcore) provides the model and common tools layer.
- [Three.js](https://threejs.org/) provides 3D rendering and orbit controls. Vendored release: 0.160.0, MIT license; see `src/theoffice/static/vendor/THREE-LICENSE`.
- DM Sans and Manrope are optional Google Fonts; the interface includes system-font fallbacks.

- Marked renders Markdown; DOMPurify sanitizes it. Both are bundled locally, with their licenses in `src/theoffice/static/vendor/`.
- [Mermaid](https://mermaid.js.org/) draws diagrams in Markdown. Vendored release: 11.17.2 (`dist/mermaid.min.js` from the npm package, integrity `sha512-V6K3C8EBdEsPFZXSKMJe6ppQOENxuHARr9GvHX4hh47lAbhMRD9qf4oEK7LoaRQxULMa80/qt5gHO73aCleBBg==`), MIT license; see `static/vendor/mermaid.LICENSE`. It loads only when a document contains a diagram.
