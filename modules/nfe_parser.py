"""Parser de XML NFe — extrai dados fiscais relevantes para a Curva ABC."""
import re
import zipfile
import io
from xml.etree import ElementTree as ET

_NS = {"nfe": "http://www.portalfiscal.inf.br/nfe"}

_CHAVE_RE = re.compile(r"\d{44}")


def extrair_chave_do_nome(nome_arquivo: str) -> str | None:
    """Extrai chave de 44 dígitos do nome do arquivo, se presente."""
    m = _CHAVE_RE.search(nome_arquivo)
    return m.group(0) if m else None


def _txt(elem, path: str, ns=_NS) -> str:
    node = elem.find(path, ns)
    return node.text.strip() if node is not None and node.text else ""


def parse_nfe_xml(conteudo: bytes) -> list[dict]:
    """
    Recebe o conteúdo bytes de um XML NFe (ou ZIP contendo XMLs).
    Retorna lista de dicts, um por item da nota.
    """
    if _is_zip(conteudo):
        resultados = []
        with zipfile.ZipFile(io.BytesIO(conteudo)) as zf:
            for nome in zf.namelist():
                if nome.lower().endswith(".xml"):
                    resultados.extend(parse_nfe_xml(zf.read(nome)))
        return resultados

    try:
        root = ET.fromstring(conteudo)
    except ET.ParseError:
        return []

    # Suporte a envelope nfeProc ou NFeProc
    nfe = root.find(".//nfe:NFe", _NS) or root.find(".//NFe")
    if nfe is None:
        nfe = root  # pode ser a própria NFe

    inf = nfe.find("nfe:infNFe", _NS) or nfe.find("infNFe")
    if inf is None:
        return []

    # Chave de acesso
    chave = inf.get("Id", "").replace("NFe", "").strip()
    if not chave or len(chave) != 44:
        # Tenta extrair de infProt
        prot = root.find(".//nfe:infProt/nfe:chNFe", _NS)
        chave = prot.text.strip() if prot is not None and prot.text else ""

    # Emitente
    emit = inf.find("nfe:emit", _NS) or inf.find("emit") or ET.Element("emit")
    cnpj_emit = _txt(emit, "nfe:CNPJ", _NS) or _txt(emit, "CNPJ")
    nome_emit = (_txt(emit, "nfe:xFant", _NS) or _txt(emit, "xFant") or
                 _txt(emit, "nfe:xNome", _NS) or _txt(emit, "xNome"))

    # Destinatário
    dest = inf.find("nfe:dest", _NS) or inf.find("dest") or ET.Element("dest")
    cnpj_dest = _txt(dest, "nfe:CNPJ", _NS) or _txt(dest, "CNPJ")

    # Dados da nota
    ide = inf.find("nfe:ide", _NS) or inf.find("ide") or ET.Element("ide")
    numero_nf = _txt(ide, "nfe:nNF", _NS) or _txt(ide, "nNF")
    data_raw = _txt(ide, "nfe:dhEmi", _NS) or _txt(ide, "dhEmi") or _txt(ide, "nfe:dEmi", _NS) or _txt(ide, "dEmi")
    data_emissao = data_raw[:10] if data_raw else ""  # yyyy-mm-dd

    # Itens
    itens = []
    dets = inf.findall("nfe:det", _NS) or inf.findall("det")
    for det in dets:
        numero_item = det.get("nItem", "")
        prod = det.find("nfe:prod", _NS) or det.find("prod")
        if prod is None:
            continue

        cprod     = _txt(prod, "nfe:cProd", _NS)   or _txt(prod, "cProd")
        xprod     = _txt(prod, "nfe:xProd", _NS)   or _txt(prod, "xProd")
        ncm       = _txt(prod, "nfe:NCM", _NS)     or _txt(prod, "NCM")
        ucom      = _txt(prod, "nfe:uCom", _NS)    or _txt(prod, "uCom")
        qcom_s    = _txt(prod, "nfe:qCom", _NS)    or _txt(prod, "qCom")
        vuncom_s  = _txt(prod, "nfe:vUnCom", _NS)  or _txt(prod, "vUnCom")
        vprod_s   = _txt(prod, "nfe:vProd", _NS)   or _txt(prod, "vProd")

        try:
            qcom   = float(qcom_s.replace(",", "."))   if qcom_s   else 0.0
            vuncom = float(vuncom_s.replace(",", ".")) if vuncom_s else 0.0
            vprod  = float(vprod_s.replace(",", "."))  if vprod_s  else 0.0
        except ValueError:
            qcom, vuncom, vprod = 0.0, 0.0, 0.0

        itens.append({
            "nfe_chave":         chave,
            "numero_item":       numero_item,
            "data_emissao":      data_emissao,
            "cnpj_emitente":     cnpj_emit,
            "nome_emitente":     nome_emit,
            "cnpj_destinatario": cnpj_dest,
            "numero_nf":         numero_nf,
            "nfe_cprod":         cprod,
            "descricao_produto": xprod,
            "ncm":               ncm,
            "unidade_nf":        ucom,
            "quantidade":        qcom,
            "valor_unitario":    vuncom,
            "valor_total":       vprod,
        })

    return itens


def _is_zip(conteudo: bytes) -> bool:
    return conteudo[:2] == b"PK"
