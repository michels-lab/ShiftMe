# Living Worlds — respaldo obligatorio de imágenes

Mandato del propietario, 10 de diciembre de 2026. Aplica a cada app de Michel’s Lab que implemente estos mundos.

- Toda imagen generada o incorporada se conserva en el repositorio GitHub de la app correspondiente, incluidos borradores y revisiones descartadas. No basta una referencia en el chat, un enlace externo, una miniatura o un hash.
- Conservar los originales sin alteración, usando nombres únicos por mundo, revisión y fase. Para ShiftMe, candidatos en `artwork-source/<world>/<revision>/`; los seis archivos aprobados se integran en `branding/wallpaper-packs/<world>/` según el catálogo real. No incluir borradores en el paquete de instalación.
- Cada revisión contiene seis fases (midnight, dawn, day, noon, dusk, night), manifiesto con SHA-256, tamaño, dimensiones y procedencia, y commit verificable. Verificar los bytes recuperados del remoto. No confundir Git LFS pointer con respaldo real.
- Si una app reutiliza un mundo, su propio repositorio debe conservar las imágenes que utiliza; preservar derechos y procedencia. No sustituir fondos existentes de Michel's Life sin aprobación.
- Ningún mundo pasa a producción si su respaldo binario no está verificado. Arte original y derivados de producción se distinguen. Mínimo de producción 1920×1080 nativo, objetivo 4K, cámara y geometría fijas. No declarar un reescalado como resolución nativa.

## Primer lote: Deep Forest Fantasy / concept-01

Seis PNG recuperados y verificados localmente (1672×941 cada uno), aún no aprobados para producción por resolución y diferencias de geometría. **Los binarios no se han transferido a GitHub**: el entorno local no tiene conectividad/credenciales Git y el conector disponible no admite archivos locales como entrada binaria directa. El siguiente inventario es evidencia local, NO respaldo remoto.

| Fase | Bytes | SHA-256 |
|---|---:|---|
| midnight | 2820014 | da650a049f188dc53e01b2c7f8472013758cf9265eff3974958895e46e13c857 |
| dawn | 3332021 | 27047f77ad07f7735495fe9450d4678ddb6fdb6004907331090bbe3a1d7004d2 |
| day | 3362219 | 7b47740a1fd47305d0c17969def8f56ea4e76ae1422d2f1f30a67dc478ef7c42 |
| noon | 3642785 | 51420222213d3f2e9d9f41d192188a9e76c89c348b990ce9aeac98799a7a6e5d |
| dusk | 2965393 | a433a2059d0a694d399506f8b38f4e2976e8d7664d844145855e9bad186ac7f3 |
| night | 2692352 | be30bcd079f413681e5f5f97b153db7e11907308af06c78b91ab1511375809a9 |

ZIP local: ShiftMe_Deep_Forest_Fantasy_originals_draft.zip; SHA-256: 66ed70dff248c55c2b7b1f606b1f240398741ad5de4bf10454259f694006ed0d.

Coordinación Michel's Life: https://github.com/michels-lab/michel-s-life/issues/270.
