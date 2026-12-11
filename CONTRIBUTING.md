# Contribución al Crypto Lakehouse

Gracias por interesarte en contribuir. Este proyecto es un portafolio de ingeniería de datos que demuestra la construcción de un data lakehouse medallion de extremo a extremo.

## Cómo contribuir

1. **Fork** el repositorio y crea una rama desde `main`:
   ```bash
   git checkout -b feat/mi-mejora
   ```

2. **Instala dependencias** de desarrollo:
   ```bash
   pip install -r requirements.txt
   ```

3. **Ejecuta las pruebas** antes de enviar cambios:
   ```bash
   pytest tests/ -v
   ```

4. **Ejecuta el pipeline completo** para validar integración:
   ```bash
   python -m src.cli pipeline
   ```

5. **Abre un Pull Request** describiendo el cambio, por qué es necesario y cómo se probó.

## Estándares de código

- Usa imports relativos dentro del paquete `src` (ej. `from .config import ...`).
- Documenta funciones públicas con docstrings en estilo NumPy/Google.
- No incluyas secretos ni claves API en el código.
- Mantén los archivos de configuración en variables de entorno o `settings.yaml`.

## Reportar bugs

Abre un issue usando la plantilla de bug report e incluye:
- Versión de Python y sistema operativo.
- Pasos para reproducir.
- Mensaje de error completo (traceback).
- Comportamiento esperado vs. observado.
