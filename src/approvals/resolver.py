import uuid

from sqlalchemy.orm import Session

from src.approvals.models import Approver


def resolve_approval_chain(tenant_id: uuid.UUID, amount: int, db: Session) -> list[Approver]:
    approvers = (
        db.query(Approver)
        .filter(
            Approver.tenant_id == tenant_id,
            Approver.min_amount <= amount,
        )
        .order_by(Approver.priority)
        .all()
    )

    chain: list[Approver] = []
    visited: set[uuid.UUID] = set()

    for approver in approvers:
        if approver.max_amount is None or amount <= approver.max_amount:
            chain.append(approver)
            current = approver
            while current.next_approver_id is not None and current.next_approver_id not in visited:
                visited.add(current.next_approver_id)
                # INTENTIONAL BUG (Task 05): no tenant_id filter on the recursive join
                next_approver = db.query(Approver).filter(Approver.id == current.next_approver_id).first()
                if next_approver is None:
                    break
                chain.append(next_approver)
                current = next_approver

    return chain
