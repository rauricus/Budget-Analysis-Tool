import re

from notification.base import NotificationParseResult, AbstractServiceParser


class CashWithdrawalFeeParser(AbstractServiceParser):
    """Parser for the fee charged when withdrawing cash at another bank's ATM.

    The fee is booked separately from the withdrawal itself and starts with PREIS FÜR,
    so it must not be claimed by CashWithdrawalParser (which anchors on BARGELDBEZUG).
    """

    PATTERN = re.compile(
        r"^PREIS\s+F(?:Ü|UE|U)R\s+BARGELDBEZUG\s+.+?\s+VOM\s+\d{2}\.\d{2}\.\d{4}\s+"
        r"KARTEN NR\.\s+(?P<card>XXXX\d{4})\s+(?P<rest>.+)$",
        re.IGNORECASE,
    )

    def supports(self, text: str) -> bool:
        return bool(self.PATTERN.match((text or "").strip()))

    def parse(self, text: str) -> NotificationParseResult:
        text_stripped = (text or "").strip()
        match = self.PATTERN.match(text_stripped)
        if not match:
            return NotificationParseResult()

        return NotificationParseResult(
            service_type="Fees",
            transaction_type_detail="Cash Withdrawal Fee",
            card_number=match.group("card"),
            reference=text_stripped,
        )
