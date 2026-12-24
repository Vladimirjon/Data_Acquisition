# Variantes locales de robustez (Refs #20)

Diez variantes de fichas incluidas en la muestra congelada de 50. No son nuevas fichas ni nuevas anotaciones; cada archivo usa el mismo doc_id de su captura original. El HTML de origen se conserva en data/raw/books/ sin modificaciones. Para resolver enlaces relativos, la base sigue siendo la source_url de la ficha original, no la ruta local de la variante.

El registro change_log.json contiene el identificador, URL de origen, rutas, transformacion, tamanos, SHA-256 y resultado de comprobacion de cada par. La comprobacion local comparo directamente los diez campos de cada original con los de su variante (UPC, titulo, categoria, descripcion literal, precio con impuesto, moneda, valoracion, stock, numero de resenas e imagen absoluta), contemplando la estructura modificada y decodificando entidades HTML. La descripcion ausente de Alice sigue ausente y la valoracion de A Gentleman's Position sigue siendo Five. Las 10 capturas originales coinciden con los tamanos y hashes de crawl_log.csv; los 20 archivos se releyeron en UTF-8 y se comprobaron sus hashes y tamanos.

No se ejecutaron M3/M4 ni se compararon sus salidas. No hay medicion de exactitud ni cambios a extractores. Esta comprobacion de conservacion de hechos es la de B; la de A se describe abajo.

Verificación de A (2026-12-23), completada: los diez campos de las diez variantes se compararon automáticamente con el gold standard, sin selectores de M3 ni M4, y tres variantes (b4a2d0025e64, e53d291c747c y 0d83a3e4414c) se revisaron además a la vista. Las otras siete no tienen revisión visual.
