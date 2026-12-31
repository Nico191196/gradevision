"""
Corrección por lote desde la terminal, para hojas con diseño propio.
La forma recomendada de usar GradeVision es la aplicación web (ver readme.md).
"""
import glob
import os
from datetime import datetime

import cv2

from gradevision_core import pipeline
from gradevision_core.export import pdf_report, visual_marker, xlsx_exporter
from gradevision_core.export.formato import formatear_nota
from gradevision_core.grading import grader
from gradevision_core.templates import roster_loader, template_loader


def procesar_examen(ruta_imagen, clave, template):
    with open(ruta_imagen, "rb") as archivo:
        imagen = pipeline.abrir_imagen(archivo.read())
    lectura = pipeline.leer_hoja_propia(imagen, template)
    resultados, correctas, total, nota = grader.calificar(lectura.respuestas, clave)
    marcada = visual_marker.marcar_hoja(lectura.imagen, lectura.burbujas, lectura.radio, resultados)
    return {
        "resultados": resultados, "correctas": correctas, "total": total, "nota": nota,
        "dudas": lectura.dudas, "imagen": cv2.imencode(".jpg", marcada)[1].tobytes(),
    }


def elegir_lista_de_alumnos():
    rosters = roster_loader.listar_rosters()
    if not rosters:
        return []
    print("=== Listas de alumnos disponibles ===")
    for i, roster in enumerate(rosters, start=1):
        print(f"  {i}. {roster['nombre']}")
    print(f"  {len(rosters) + 1}. No usar ninguna lista")
    while True:
        eleccion = input("\n¿Qué lista de alumnos usar? (número): ").strip()
        if eleccion.isdigit() and 1 <= int(eleccion) <= len(rosters):
            return rosters[int(eleccion) - 1]["alumnos"]
        if eleccion == str(len(rosters) + 1):
            return []
        print("  Número inválido.")


def elegir_alumno_de_lista(alumnos, ya_asignados):
    """
    Muestra la lista completa de alumnos, marcando cuáles ya fueron
    asignados en esta tanda, y devuelve el nombre elegido (por número
    de la lista, escrito directamente, o None si se deja vacío).
    """
    print("\nAlumnos:")
    for i, alumno in enumerate(alumnos, start=1):
        marca = "  (ya asignado)" if alumno in ya_asignados else ""
        print(f"  {i}. {alumno}{marca}")

    while True:
        eleccion = input(
            "\n¿A qué alumno corresponde esta hoja? "
            "(número, escribir el nombre, o Enter para usar el nombre del archivo): "
        ).strip()

        if eleccion == "":
            return None

        if eleccion.isdigit() and 1 <= int(eleccion) <= len(alumnos):
            elegido = alumnos[int(eleccion) - 1]
            if elegido in ya_asignados:
                confirmar = input(f"'{elegido}' ya fue asignado antes en esta tanda. ¿Confirmás igual? (s/n): ").strip().lower()
                if confirmar != "s":
                    continue
            return elegido

        # Si no es un número válido, lo tratamos como el nombre escrito directamente
        return eleccion


def main():
    template, clave = template_loader.elegir_examen_interactivo()
    alumnos = elegir_lista_de_alumnos()

    rutas = sorted(
        r for r in glob.glob("sample_data/exams/*")
        if r.lower().endswith((".jpg", ".jpeg", ".png"))
    )
    print(f"\nSe encontraron {len(rutas)} fotos para procesar.\n")

    hojas, ya_asignados, fallidos = [], set(), 0
    for ruta in rutas:
        nombre = os.path.basename(ruta)
        print(f"--- {nombre} ---")
        try:
            datos = procesar_examen(ruta, clave, template)
        except Exception as error:  # una foto con problemas no corta el lote
            print(f"FALLÓ: {error}\n")
            fallidos += 1
            continue
        print(f"Correctas: {datos['correctas']}/{datos['total']}  |  Nota: {formatear_nota(datos['nota'])}")
        if datos["dudas"]:
            print(f"REVISAR a mano las preguntas: {', '.join(map(str, datos['dudas']))}")
        elegido = elegir_alumno_de_lista(alumnos, ya_asignados) if alumnos else None
        if elegido:
            ya_asignados.add(elegido)
        hojas.append({**datos, "alumno": elegido or nombre})
        print()

    if hojas:
        # Una carpeta por corrida: nunca se pisan resultados anteriores
        carpeta = os.path.join("resultados", datetime.now().strftime("%Y-%m-%d_%H%M%S"))
        os.makedirs(carpeta)
        with open(os.path.join(carpeta, "notas.xlsx"), "wb") as archivo:
            archivo.write(xlsx_exporter.generar_planilla(hojas, clave))
        with open(os.path.join(carpeta, "informes.pdf"), "wb") as archivo:
            archivo.write(pdf_report.generar_informes(template["nombre"], hojas))
        print(f"Resultados guardados en: {carpeta}")
        print("IMPORTANTE: mirá en informes.pdf que ninguna hoja haya quedado al revés.")
    print(f"\n--- {len(hojas)} corregidas, {fallidos} fallidas ---")


if __name__ == "__main__":
    main()
