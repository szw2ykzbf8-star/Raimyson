from modules.google_sheets import atualizar_linha, ler_df


def _safe_int(v):
    try:
        return int(float(v)) if str(v).strip() not in ("", "nan") else 0
    except Exception:
        return 0


def tentar_encerrar_cotacao(cot_id_chk, df_compras_all, df_cd_all) -> bool:
    """Close cotação if all regular orders sent and all direct purchases done.

    Returns True if the cotação was closed, False otherwise.
    """
    mask_cot = df_compras_all["cotacao_id"].apply(_safe_int) == cot_id_chk
    todas_compras = df_compras_all[mask_cot]
    compras_ok = (
        not todas_compras.empty and
        todas_compras["pedido_gerado"].apply(
            lambda v: str(v).strip().lower() not in ("false", "0", "")
        ).all()
    )
    mask_cd = df_cd_all["cotacao_id"].apply(_safe_int) == cot_id_chk
    todas_cd = df_cd_all[mask_cd]
    cd_ok = todas_cd.empty or todas_cd["comprado"].apply(
        lambda v: str(v).strip().lower() not in ("false", "0", "")
    ).all()
    if compras_ok and cd_ok:
        atualizar_linha("cotacoes", str(cot_id_chk), {"status": "encerrada"})
        df_peds = ler_df("pedidos")
        if not df_peds.empty:
            for _, ped_row in df_peds[df_peds["cotacao_id"].apply(_safe_int) == cot_id_chk].iterrows():
                atualizar_linha("pedidos", str(ped_row["id"]), {"status": "concluido"})
        return True
    return False
