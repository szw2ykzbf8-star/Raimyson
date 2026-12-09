"""Leitura otimizada de XMLs NFe do Google Drive via service account."""
import os
import io
from modules.nfe_parser import extrair_chave_do_nome, parse_nfe_xml

_FOLDER_ID = "1_Zk-LM68zCENqvacEJQkw10Rwej5JyPb"
_SCOPES    = ["https://www.googleapis.com/auth/drive.readonly"]


def _get_service():
    from google.oauth2 import service_account
    from googleapiclient.discovery import build
    import json

    json_str = os.environ.get("GOOGLE_CREDENTIALS_JSON", "")
    if json_str:
        info = json.loads(json_str)
        creds = service_account.Credentials.from_service_account_info(info, scopes=_SCOPES)
    else:
        cred_path = os.environ.get("GOOGLE_CREDENTIALS_PATH", "h-hoteis-compras-ab8bb9c498fc.json")
        creds = service_account.Credentials.from_service_account_file(cred_path, scopes=_SCOPES)
    return build("drive", "v3", credentials=creds, cache_discovery=False)


def listar_arquivos_drive(folder_id: str = _FOLDER_ID) -> list[dict]:
    """
    Lista recursivamente todos os XMLs e ZIPs na pasta.
    Retorna lista de {id, name, chave_nome, mimeType}.
    Extrai a chave de 44 dígitos do nome do arquivo quando possível.
    """
    service = _get_service()
    arquivos = []
    _listar_recursivo(service, folder_id, arquivos)
    return arquivos


def _listar_recursivo(service, folder_id: str, resultado: list):
    page_token = None
    while True:
        query = f"'{folder_id}' in parents and trashed = false"
        resp = service.files().list(
            q=query,
            fields="nextPageToken, files(id, name, mimeType)",
            pageToken=page_token,
            pageSize=1000,
        ).execute()

        for f in resp.get("files", []):
            if f["mimeType"] == "application/vnd.google-apps.folder":
                _listar_recursivo(service, f["id"], resultado)
            elif f["name"].lower().endswith((".xml", ".zip")):
                resultado.append({
                    "id":         f["id"],
                    "name":       f["name"],
                    "chave_nome": extrair_chave_do_nome(f["name"]),
                    "mimeType":   f["mimeType"],
                })

        page_token = resp.get("nextPageToken")
        if not page_token:
            break


def baixar_arquivo(file_id: str) -> bytes:
    """Baixa o conteúdo de um arquivo do Drive em memória."""
    from googleapiclient.http import MediaIoBaseDownload
    service = _get_service()
    request = service.files().get_media(fileId=file_id)
    buf = io.BytesIO()
    downloader = MediaIoBaseDownload(buf, request)
    done = False
    while not done:
        _, done = downloader.next_chunk()
    return buf.getvalue()


def importar_novos_xmls(chaves_existentes: set[str]) -> tuple[list[dict], int]:
    """
    Compara arquivos do Drive com chaves já importadas.
    Baixa e parseia apenas os novos.
    Retorna (lista_de_itens, quantidade_ignorada).
    """
    arquivos = listar_arquivos_drive()
    novos, ignorados = [], 0

    for arq in arquivos:
        chave_nome = arq["chave_nome"]
        # Se a chave está no nome e já existe no banco, pula sem baixar
        if chave_nome and chave_nome in chaves_existentes:
            ignorados += 1
            continue

        conteudo = baixar_arquivo(arq["id"])
        itens = parse_nfe_xml(conteudo)

        for item in itens:
            if item["nfe_chave"] in chaves_existentes:
                ignorados += 1
                break
        else:
            novos.extend(itens)
            if itens:
                chaves_existentes.add(itens[0]["nfe_chave"])

    return novos, ignorados
