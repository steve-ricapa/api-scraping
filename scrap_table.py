import requests
import boto3
import uuid
from datetime import datetime

def lambda_handler(event, context):
    # Año a consultar (puedes parametrizar esto via event si quieres mas flexibilidad)
    anio = event.get('anio', datetime.utcnow().year) if event else datetime.utcnow().year

    url = f"https://ultimosismo.igp.gob.pe/api/ultimo-sismo/ajaxb/{anio}"

    # Realizar la solicitud HTTP a la API real (JSON, no HTML)
    response = requests.get(url, timeout=15)
    if response.status_code != 200:
        return {
            'statusCode': response.status_code,
            'body': 'Error al acceder a la API del IGP'
        }

    try:
        sismos = response.json()
    except ValueError:
        return {
            'statusCode': 502,
            'body': 'La API no devolvio un JSON valido'
        }

    if not isinstance(sismos, list):
        return {
            'statusCode': 502,
            'body': 'Formato de respuesta inesperado'
        }

    # Transformar cada registro al formato que vamos a guardar
    rows = []
    for sismo in sismos:
        codigo_corto = sismo.get('codigo', '')  # ej. "2026-0376"
        cod_reporte = f"IGP/CENSIS/RS {codigo_corto}" if codigo_corto else ''

        fecha_local = sismo.get('fecha_local', '')  # ej. "2026-01-01T00:00:00.000Z"
        hora_local = sismo.get('hora_local', '')    # ej. "1970-01-01T05:20:25.000Z" (solo la hora importa)

        fecha_str = fecha_local[:10] if fecha_local else ''  # "2026-01-01"
        hora_str = hora_local[11:19] if hora_local else ''   # "05:20:25"

        rows.append({
            '#': sismo.get('numero_reporte'),
            'Cod reporte': cod_reporte,
            'Referencia': sismo.get('referencia', ''),
            'Magnitud': sismo.get('magnitud', ''),
            'Fecha y hora de origen local': f"{fecha_str} {hora_str}".strip(),
            'id': str(uuid.uuid4()),
        })

    # Guardar los datos en DynamoDB
    dynamodb = boto3.resource('dynamodb')
    table = dynamodb.Table('SismosWebScrapping')

    # Eliminar todos los elementos de la tabla antes de agregar los nuevos
    scan = table.scan()
    with table.batch_writer() as batch:
        for each in scan['Items']:
            batch.delete_item(Key={'id': each['id']})

    # Insertar los nuevos datos
    with table.batch_writer() as batch:
        for row in rows:
            batch.put_item(Item=row)

    return {
        'statusCode': 200,
        'body': {
            'total_registros': len(rows),
            'anio_consultado': anio,
        }
    }