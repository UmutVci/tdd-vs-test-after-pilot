class PointsLedger:
    def __init__(self) -> None:
        raise NotImplementedError

    def purchase(self, member: str, amount_cents: int, day: int) -> str:
        raise NotImplementedError

    def redeem(self, member: str, points: int, day: int) -> str:
        raise NotImplementedError

    def refund(self, txn_id: str, day: int) -> None:
        raise NotImplementedError

    def balance(self, member: str, day: int) -> int:
        raise NotImplementedError

    def tier(self, member: str, day: int) -> str:
        raise NotImplementedError
