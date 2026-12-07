"""
Respaldos de la base de datos (SQLite).

- Automático: la primera vez en el día que el admin abre Inicio se guarda
  una copia en la carpeta respaldos/ (se conservan las últimas 30).
- Descarga: un .zip con la base y las fotos de los productos, para
  guardarlo fuera del notebook (pendrive, Drive, correo).

La copia se hace con la función backup de SQLite, que entrega una copia
completa aunque en ese momento se esté registrando una venta.

Cómo restaurar (con el servidor detenido):
1. Renombrar db.sqlite3 a db_anterior.sqlite3 (por si acaso).
2. Copiar el archivo del respaldo a la carpeta del proyecto con el nombre db.sqlite3.
3. Si el respaldo es un .zip, copiar también su carpeta media/ (fotos).
4. Iniciar el servidor de nuevo.
"""
import logging
import os
import sqlite3
import tempfile
import zipfile
from datetime import datetime
from pathlib import Path

from django.conf import settings
from django.db import connection
from django.utils import timezone

logger = logging.getLogger(__name__)

CANTIDAD_A_CONSERVAR = 30
DIAS_SIN_DESCARGA_PARA_AVISAR = 7
PREFIJO = "respaldo_"
ARCHIVO_ULTIMA_DESCARGA = "ultima_descarga.txt"

INSTRUCCIONES = """Respaldo de Mundo Cartas
Generado: {generado}

Contenido:
- db.sqlite3: toda la información del sistema (productos, ventas, movimientos, usuarios).
- media/: fotos de los productos.

Cómo restaurar (con el servidor detenido):
1. En la carpeta del proyecto, renombrar db.sqlite3 a db_anterior.sqlite3.
2. Copiar el db.sqlite3 de este respaldo a la carpeta del proyecto.
3. Copiar la carpeta media/ de este respaldo encima de la carpeta media/ del proyecto.
4. Iniciar el servidor de nuevo.
"""


class ErrorRespaldo(Exception):
    pass


def carpeta_respaldos():
    carpeta = Path(getattr(settings, "RESPALDOS_DIR", settings.BASE_DIR / "respaldos"))
    carpeta.mkdir(parents=True, exist_ok=True)
    return carpeta


def copiar_base(destino):
    """Copia consistente de la base en el archivo destino (Path o ':memory:')."""
    if connection.vendor != "sqlite":
        raise ErrorRespaldo("El respaldo solo funciona con SQLite.")

    # Se usa la misma conexión de Django: copia la base que el sistema está usando
    connection.ensure_connection()
    copia = sqlite3.connect(destino)

    try:
        connection.connection.backup(copia)
        return copia
    except Exception:
        copia.close()
        raise


def listar_respaldos():
    """Respaldos automáticos guardados, del más nuevo al más antiguo."""
    return sorted(
        carpeta_respaldos().glob(f"{PREFIJO}*.sqlite3"),
        key=lambda ruta: ruta.name,
        reverse=True,
    )


def borrar_antiguos():
    for ruta in listar_respaldos()[CANTIDAD_A_CONSERVAR:]:
        ruta.unlink(missing_ok=True)


def respaldo_automatico():
    """
    Crea el respaldo del día si todavía no existe.
    Devuelve la ruta creada o None si ya estaba hecho.
    """
    hoy = timezone.localdate()
    destino = carpeta_respaldos() / f"{PREFIJO}{hoy:%Y-%m-%d}.sqlite3"

    if destino.exists():
        return None

    # Se escribe primero con otro nombre: si algo falla no queda un respaldo a medias
    temporal = destino.with_suffix(".tmp")
    copia = copiar_base(temporal)
    copia.close()
    os.replace(temporal, destino)

    borrar_antiguos()
    return destino


def respaldo_automatico_seguro():
    """Igual que respaldo_automatico, pero un error nunca rompe la página."""
    try:
        return respaldo_automatico(), None
    except Exception as error:
        logger.exception("No se pudo crear el respaldo automático")
        return None, str(error)


def generar_zip():
    """
    Devuelve un archivo temporal abierto con el .zip del respaldo
    (base de datos + fotos + instrucciones). Se borra solo al cerrarlo.
    """
    copia = copiar_base(":memory:")
    try:
        datos = copia.serialize()
    finally:
        copia.close()

    generado = timezone.localtime().strftime("%d/%m/%Y %H:%M:%S")
    archivo = tempfile.TemporaryFile()

    with zipfile.ZipFile(archivo, "w", compression=zipfile.ZIP_DEFLATED) as zip_respaldo:
        zip_respaldo.writestr("db.sqlite3", datos)
        zip_respaldo.writestr("LEEME.txt", INSTRUCCIONES.format(generado=generado))

        media = Path(settings.MEDIA_ROOT)
        if media.is_dir():
            for ruta in media.rglob("*"):
                if ruta.is_file():
                    zip_respaldo.write(ruta, Path("media") / ruta.relative_to(media))

    archivo.seek(0)
    return archivo


def registrar_descarga():
    (carpeta_respaldos() / ARCHIVO_ULTIMA_DESCARGA).write_text(
        timezone.now().isoformat(), encoding="utf-8"
    )


def ultima_descarga():
    ruta = carpeta_respaldos() / ARCHIVO_ULTIMA_DESCARGA

    try:
        return datetime.fromisoformat(ruta.read_text(encoding="utf-8").strip())
    except (OSError, ValueError):
        return None


def estado_respaldos():
    """Datos para mostrar en Inicio y en Reportes."""
    descargado = ultima_descarga()
    respaldos = listar_respaldos()
    dias = (timezone.now() - descargado).days if descargado else None

    return {
        "ultima_descarga": descargado,
        "dias_sin_descarga": dias,
        "avisar": dias is None or dias >= DIAS_SIN_DESCARGA_PARA_AVISAR,
        "ultimo_automatico": respaldos[0].name if respaldos else None,
        "cantidad_automaticos": len(respaldos),
        "carpeta": str(carpeta_respaldos()),
    }
