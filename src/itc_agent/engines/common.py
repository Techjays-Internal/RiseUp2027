from ..tools import Workspace


def task_prompt(ws: Workspace) -> str:
    c = ws.case
    return (
        f"Reconcile ITC for {c.client_name} (GSTIN {c.client_gstin}) for tax period {c.period}. "
        f"Books have {len(c.books)} purchase invoices, GSTR-2B has {len(c.gstr2b)} rows, and next period's "
        f"GSTR-2B has {len(c.gstr2b_next)} rows."
    )
