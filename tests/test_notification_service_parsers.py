#!/usr/bin/env python3
"""Test notification service parsers for Twint and Lastschrift variants."""
import sys
import os

# Add src directory to path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'src'))

from notification.parsers.twint_send_parser import TwintSendParser
from notification.parsers.bank_package_fee_parser import BankPackageFeeParser
from notification.parsers.cash_withdrawal_fee_parser import CashWithdrawalFeeParser
from notification.parsers.cash_withdrawal_parser import CashWithdrawalParser
from notification.parsers.card_purchase_parser import CardPurchaseParser
from notification.parsers.efinance_purchase_parser import EFinancePurchaseParser
from notification.parsers.credit_transfer_parser import CreditTransferParser
from notification.parsers.account_transfer_parser import AccountTransferParser
from notification.parsers.debit_direct_parser import DebitDirectParser
from notification.parsers.payment_parser import PaymentParser
from notification.parsers.standing_order_parser import StandingOrderParser
from notification.parsers.twint_receive_parser import TwintReceiveParser
from notification.parsers.twint_purchase_parser import TwintPurchaseParser
from notification.parsers.postfinance_card_refund_parser import PostFinanceCardRefundParser
from notification.parsers.online_shopping_refund_parser import OnlineShoppingRefundParser
from notification.parsers.foreign_payment_parser import ForeignPaymentParser


def test_card_purchase_parser_for_generic_card_purchase():
    """CardPurchaseParser should parse generic card purchases without provider."""
    parser = CardPurchaseParser()
    text = "KAUF/DIENSTLEISTUNG VOM 27.03.2025 KARTEN NR. XXXX4821 YOOJI'S ROSENGARTEN BIEL SCHWEIZ"

    assert parser.supports(text), "Card purchase parser should support generic card purchase format"

    result = parser.parse(text)
    assert result.service_type == "Card Purchase"
    assert result.provider == ""
    assert result.transaction_type_detail == "Purchase/Service"
    assert result.card_number == "XXXX4821"
    assert result.merchant == "YOOJI'S ROSENGARTEN"
    assert result.location == "BIEL"


def test_card_purchase_parser_for_online_shopping():
    """CardPurchaseParser should parse online shopping card purchases."""
    parser = CardPurchaseParser()
    text = "KAUF/ONLINE-SHOPPING VOM 27.03.2025 KARTEN NR. XXXX4821 APPLE.COM/BILL CORK"

    assert parser.supports(text), "Card purchase parser should support online shopping format"

    result = parser.parse(text)
    assert result.service_type == "Card Purchase"
    assert result.provider == ""
    assert result.transaction_type_detail == "Purchase/Online Shopping"
    assert result.card_number == "XXXX4821"
    assert result.merchant == "APPLE.COM/BILL"
    assert result.location == "CORK"


def test_card_purchase_parser_for_foreign_currency():
    """CardPurchaseParser should parse card purchases with foreign currency conversion block."""
    parser = CardPurchaseParser()
    text = "APPLE PAY KAUF/ONLINE-SHOPPING VOM 25.03.2025 USD 19.99 ZUM KURS VON 0.9200 BETRAG IN KONTOWÄHRUNG 18.39 1.5% BEARBEITUNGSZUSCHLAG 0.28 KARTEN NR. XXXX4821 CLOUDSERVICE INC SAN JOSE"

    assert parser.supports(text), "Card purchase parser should support foreign currency format"

    result = parser.parse(text)
    assert result.service_type == "Card Purchase"
    assert result.provider == "Apple Pay"
    assert result.transaction_type_detail == "Purchase/Online Shopping"
    assert result.card_number == "XXXX4821"
    assert result.merchant == "CLOUDSERVICE INC SAN"
    assert result.location == "JOSE"


def test_efinance_purchase_parser_without_card_number():
    """EFinancePurchaseParser should parse online shopping notifications with payment ID/order reference."""
    parser = EFinancePurchaseParser()
    text = "KAUF/ONLINE-SHOPPING VOM 19.01.2025 ONLINE HAUSHALT AG N/A PAYMENT ID 250119000000000000 BESTELLNUMMER DP-P-00000000"

    assert parser.supports(text), "Online shopping parser should support payment ID format"

    result = parser.parse(text)
    assert result.service_type == "Card Purchase"
    assert result.provider == ""
    assert result.transaction_type_detail == "Purchase/Online Shopping"
    assert result.card_number == ""
    assert result.merchant == "ONLINE HAUSHALT AG"
    assert result.location == ""
    assert result.reference == "PAYMENT ID 250119000000000000 BESTELLNUMMER DP-P-00000000"


def test_efinance_purchase_parser_with_billing_descriptor_and_provider():
    """EFinancePurchaseParser should accept a billing domain instead of 'N/A' and keep the provider."""
    parser = EFinancePurchaseParser()
    text = (
        "PF PAY KAUF/ONLINE-SHOPPING VOM 18.04.2025 FIKTIVE DIGITAL GMBH "
        "BILLING.PAY.DEMO.CH PAYMENT ID 000A00D0 BESTELLNUMMER AB00CD00"
    )

    assert parser.supports(text), "Online shopping parser should support a billing descriptor"

    result = parser.parse(text)
    assert result.service_type == "Card Purchase"
    assert result.provider == "Pf Pay"
    assert result.transaction_type_detail == "Purchase/Online Shopping"
    assert result.card_number == ""
    assert result.merchant == "FIKTIVE DIGITAL GMBH"
    assert result.location == ""
    assert result.reference == "PAYMENT ID 000A00D0 BESTELLNUMMER AB00CD00"


def test_cash_withdrawal_parser():
    """CashWithdrawalParser should parse cash withdrawal transactions."""
    parser = CashWithdrawalParser()
    text = "BARGELDBEZUG VOM 27.03.2025 KARTEN NR. XXXX4821 EINKAUFSZENTRUM METROPOLE BIEL"

    assert parser.supports(text), "Cash withdrawal parser should support valid cash withdrawal format"

    result = parser.parse(text)
    assert result.service_type == "Cash Withdrawal"
    assert result.transaction_type_detail == "Cash Withdrawal"
    assert result.card_number == "XXXX4821"
    assert result.merchant == "EINKAUFSZENTRUM METROPOLE"
    assert result.location == "BIEL"


def test_cash_withdrawal_parser_with_foreign_currency():
    """CashWithdrawalParser should skip the currency conversion and drop the country marker."""
    parser = CashWithdrawalParser()
    text = "BARGELDBEZUG VOM 22.04.2025 EUR 150.00 ZUM KURS VON 0.9567 KARTEN NR. XXXX4821 BAHNHOF BEISPIELSTADT (CH)"

    assert parser.supports(text), "Cash withdrawal parser should support foreign currency withdrawals"

    result = parser.parse(text)
    assert result.service_type == "Cash Withdrawal"
    assert result.card_number == "XXXX4821"
    assert result.merchant == "BAHNHOF"
    assert result.location == "BEISPIELSTADT"


def test_credit_transfer_parser_salary_credit():
    """CreditTransferParser should parse salary-like credit transfer format."""
    parser = CreditTransferParser()
    text = "GUTSCHRIFT AUFTRAGGEBER: ALPENWERK AG INDUSTRIESTRASSE 12 CH-5430 WETTINGEN AG MITTEILUNGEN: SALAER MAERZ 2025 REFERENZEN: SALA80E5ED528784F48B451A4175649C112 9988776655/1XXXX 250325CH7LMNQRTS"

    assert parser.supports(text), "Credit transfer parser should support salary credit format"

    result = parser.parse(text)
    assert result.service_type == "Credit"
    assert result.transaction_type_detail == "Credit"
    assert result.counterparty == "ALPENWERK AG INDUSTRIESTRASSE 12 CH-5430 WETTINGEN AG"
    assert "SALAER MAERZ 2025" in result.reference


def test_credit_transfer_parser_sender_credit_with_iban():
    """CreditTransferParser should parse ABSENDER credit format with IBAN."""
    parser = CreditTransferParser()
    text = "GUTSCHRIFT CH6709000000400025000 ABSENDER: VIVAO SYMPANY AG PETER MERIAN-WEG 4 4052 BASEL MITTEILUNGEN: RECHNUNG NR.: 201941771110536469 WE DER ANDREAS110536469 WEDER ANDREASB ETRIFFT DIV. ABRECHNUNGEN REFERENZEN: SYM95CB11F8253446278F81749F26F10588"

    assert parser.supports(text), "Credit transfer parser should support ABSENDER format"

    result = parser.parse(text)
    assert result.service_type == "Credit"
    assert result.transaction_type_detail == "Credit"
    assert result.counterparty_iban == "CH6709000000400025000"
    assert result.counterparty == "VIVAO SYMPANY AG PETER MERIAN-WEG 4 4052 BASEL"
    assert "RECHNUNG NR." in result.reference


def test_konto_transfer_parser_for_debit_transfer_to_iban():
    """KontoTransferParser should parse KONTOUEBERTRAG AUF format with IBAN and message."""
    parser = AccountTransferParser()
    text = "KONTOÜBERTRAG AUF CH5600000000000000000 ZMITTAG 13.1."

    assert parser.supports(text), "Konto transfer parser should support AUF format"

    result = parser.parse(text)
    assert result.service_type == "Account Transfer"
    assert result.transaction_type_detail == "Account Transfer Auf"
    assert result.merchant == "ZMITTAG 13.1."
    assert result.counterparty_iban == "CH5600000000000000000"
    assert result.reference == "ZMITTAG 13.1."


def test_cash_withdrawal_fee_parser():
    """CashWithdrawalFeeParser should parse the fee for a withdrawal at another bank's ATM."""
    parser = CashWithdrawalFeeParser()
    text = "PREIS FÜR BARGELDBEZUG AM BANCOMAT IM INLAND VOM 22.03.2025 KARTEN NR. XXXX4821 MUSTERBANK BIEL (BM) BIEL (CH)"

    assert parser.supports(text), "Cash withdrawal fee parser should support the fee format"
    assert not CashWithdrawalParser().supports(text), "The withdrawal parser must not claim the fee"

    result = parser.parse(text)
    assert result.service_type == "Fees"
    assert result.transaction_type_detail == "Cash Withdrawal Fee"
    assert result.card_number == "XXXX4821"
    assert result.reference == text


def test_bank_package_fee_parser():
    """BankPackageFeeParser should parse bank package fee notifications."""
    parser = BankPackageFeeParser()
    text = "PREIS FÜR BANKPAKET SMART 02.2025"

    assert parser.supports(text), "Bank package fee parser should support fee format"

    result = parser.parse(text)
    assert result.service_type == "Fees"
    assert result.transaction_type_detail == "Bank Package Fee"
    assert result.reference == "PREIS FÜR BANKPAKET SMART 02.2025"


def test_twint_send_parser_supports():
    """TwintSendParser should detect TWINT transaction texts"""
    parser = TwintSendParser()
    text = "TWINT GELD SENDEN VOM 26.03.2025 VON TELEFON-NR. +41795555111 AN TELEFON-NR. +41796666222 KEBAB, IMBISS MITTEILUNGEN: KEBAB"

    assert parser.supports(text), "TWINT parser should support valid TWINT text"


def test_twint_send_parser_parse():
    """TwintSendParser should extract counterparty and transaction type."""
    parser = TwintSendParser()
    text = "TWINT GELD SENDEN VOM 26.03.2025 VON TELEFON-NR. +41795555111 AN TELEFON-NR. +41796666222 KEBAB, IMBISS MITTEILUNGEN: KEBAB"

    result = parser.parse(text)
    assert result.service_type == "Twint"
    assert result.provider == "Twint"
    assert result.transaction_type_detail == "Send Money"
    assert result.merchant == ""
    assert "+41796666222 KEBAB, IMBISS" in result.counterparty
    assert result.reference == "MITTEILUNGEN: KEBAB"


def test_twint_send_parser_direct_supports():
    """TwintSendParser should detect direct TWINT send texts (without sender phone)"""
    parser = TwintSendParser()
    text = "TWINT GELD SENDEN VOM 22.03.2025 AN TELEFON-NR. +41790000000 , MAX MUSTER MITTEILUNGEN: ESSEN GESTERN ABEND"

    assert parser.supports(text), "TWINT parser should support direct send format"


def test_twint_send_parser_direct_parse():
    """TwintSendParser should parse direct send format (without sender phone)"""
    parser = TwintSendParser()
    text = "TWINT GELD SENDEN VOM 22.03.2025 AN TELEFON-NR. +41790000000 , MAX MUSTER MITTEILUNGEN: ESSEN GESTERN ABEND"

    result = parser.parse(text)
    assert result.service_type == "Twint"
    assert result.provider == "Twint"
    assert result.transaction_type_detail == "Send Money"
    assert result.merchant == ""
    assert "+41790000000" in result.counterparty
    assert "MAX MUSTER" in result.counterparty
    assert result.reference == "MITTEILUNGEN: ESSEN GESTERN ABEND"


def test_twint_send_parser_direct_parse_without_mitteilungen():
    """TwintSendParser should parse direct send format with only name, no message"""
    parser = TwintSendParser()
    text = "TWINT GELD SENDEN VOM 22.03.2025 AN TELEFON-NR. +41790000000 , MAX MUSTER"

    result = parser.parse(text)
    assert result.service_type == "Twint"
    assert result.provider == "Twint"
    assert result.transaction_type_detail == "Send Money"
    assert result.merchant == ""
    assert "+41790000000" in result.counterparty
    assert "MAX MUSTER" in result.counterparty
    assert result.reference == ""


def test_twint_receive_parser_supports():
    """TwintReceiveParser should detect TWINT receive transaction texts."""
    parser = TwintReceiveParser()
    text = "TWINT GELD EMPFANGEN VOM 25.01.2025 VON TELEFON-NR. +41790000000 MAX MUSTER MITTEILUNGEN: TEST"

    assert parser.supports(text), "TWINT receive parser should support valid receive format"


def test_twint_receive_parser_parse():
    """TwintReceiveParser should extract sender into counterparty and message into reference."""
    parser = TwintReceiveParser()
    text = "TWINT GELD EMPFANGEN VOM 25.01.2025 VON TELEFON-NR. +41790000000 MAX MUSTER MITTEILUNGEN: TEST"

    result = parser.parse(text)
    assert result.service_type == "Twint"
    assert result.provider == "Twint"
    assert result.transaction_type_detail == "Receive Money"
    assert result.merchant == ""
    assert "+41790000000" in result.counterparty
    assert "MAX MUSTER" in result.counterparty
    assert result.reference == "MITTEILUNGEN: TEST"


def test_twint_purchase_parser_parse():
    """TwintPurchaseParser should parse TWINT merchant purchase notifications."""
    parser = TwintPurchaseParser()
    text = "TWINT KAUF/DIENSTLEISTUNG VOM 27.02.2025 MUSTER CAFE YVERDON-LES-BAINS (CH)"

    assert parser.supports(text), "TWINT purchase parser should support merchant purchase format"

    result = parser.parse(text)
    assert result.service_type == "Twint"
    assert result.provider == "Twint"
    assert result.transaction_type_detail == "Purchase/Service"
    assert result.merchant == "MUSTER CAFE"
    assert result.location == "YVERDON-LES-BAINS"


def test_debit_direct_parser():
    """DebitDirectParser should parse Debit Direct format"""
    parser = DebitDirectParser()
    text = "AUFTRAG CH-DD-BASISLASTSCHRIFT ID-NR. DES ZAHLUNGSEMPFÄNGERS: 41101000000123456 REFERENZ-NR: TAXA2589-695B-4A7B-B290-C9A7BEF7001 ZAHLUNGSEMPFÄNGER: STEUERDIENSTE REGION WEST MITTEILUNGEN: 2025/04/01 / 7045128 TRANSAKTIONS-ID: 305-77445512"

    assert parser.supports(text), "Should support Debit Direct format"

    result = parser.parse(text)
    assert result.service_type == "Direct Debit"
    assert result.transaction_type_detail == "Direct Debit (CH-DD)"
    assert result.counterparty == "STEUERDIENSTE REGION WEST"
    assert result.counterparty_iban == "41101000000123456"
    assert "2025/04/01 / 7045128" in result.reference


def test_payment_parser_keeps_counterparty_starting_with_ch():
    """PaymentParser must not treat a counterparty word starting with 'CH' as the IBAN."""
    parser = PaymentParser()
    text = "LASTSCHRIFT CH4830000001891806603 HERR DR. MED. DENT. CHRISTIAN MUSTER KASERNENSTRASSE 26 5000 AARAU"

    result = parser.parse(text)
    assert result.counterparty_iban == "CH4830000001891806603"
    assert result.counterparty == "HERR DR. MED. DENT. CHRISTIAN MUSTER KASERNENSTRASSE 26 5000 AARAU"


def test_payment_parser():
    """PaymentParser should parse standard and bank-route payment formats."""
    parser = PaymentParser()
    text = "LASTSCHRIFT CH6330000011998877665 SUNRISE GMBH POSTFACH 8050 ZURICH"
    bank_route_text = "LASTSCHRIFT MUSTERBANK AG MUSTERSTRASSE 12 6002 LUZERN CH5600000000000000000 MOBILITY MUSTER GENOSSENSCHAFT 6343 ROTKREUZ"

    assert parser.supports(text), "Should support Zahlung format"
    assert parser.supports(bank_route_text), "Should support Zahlung format with bank route details"

    result = parser.parse(text)
    assert result.service_type == "Direct Debit"
    assert result.transaction_type_detail == "Payment"
    assert result.counterparty_iban == "CH6330000011998877665"
    assert "SUNRISE GMBH POSTFACH 8050 ZURICH" in result.counterparty

    bank_route_result = parser.parse(bank_route_text)
    assert bank_route_result.service_type == "Direct Debit"
    assert bank_route_result.transaction_type_detail == "Payment"
    assert bank_route_result.counterparty_iban == "CH5600000000000000000"
    assert bank_route_result.counterparty == "MOBILITY MUSTER GENOSSENSCHAFT 6343 ROTKREUZ"
    assert bank_route_result.reference == "MUSTERBANK AG MUSTERSTRASSE 12 6002 LUZERN"


def test_standing_order_parser():
    """StandingOrderParser should parse Dauerauftrag (standing order) format"""
    parser = StandingOrderParser()
    text = "LASTSCHRIFT DAUERAUFTRAG: 90-33445566 CH3409000000802999554 FAMILIENKASSE MUSTERHAUSEN SENDER REFERENZ: FAMILIENZULAGE"

    assert parser.supports(text), "Should support Dauerauftrag format"

    result = parser.parse(text)
    assert result.service_type == "Direct Debit"
    assert result.transaction_type_detail == "Standing Order"
    assert result.counterparty_iban == "CH3409000000802999554"
    assert result.reference == "90-33445566"


def test_postfinance_card_refund_parser():
    """PostFinanceCardRefundParser should parse PostFinance Card refund format"""
    parser = PostFinanceCardRefundParser()
    text = "GUTSCHRIFT POSTFINANCE CARD VOM 04.04.2025 KARTEN NR. XXXX1384 UEFA WOMEN'S EURO 2025 NYON (CH)"

    assert parser.supports(text), "Should support PostFinance Card refund format"

    result = parser.parse(text)
    assert result.service_type == "PostFinance Card Refund"
    assert result.transaction_type_detail == "Refund"
    assert result.card_number == "XXXX1384"
    assert result.merchant == "UEFA WOMEN'S EURO 2025 NYON"
    assert result.location == "CH"


def test_postfinance_card_refund_parser_with_provider():
    """PostFinanceCardRefundParser should keep an optional provider prefix."""
    parser = PostFinanceCardRefundParser()
    text = "APPLE PAY GUTSCHRIFT POSTFINANCE CARD VOM 20.04.2025 KARTEN NR. XXXX4821 FIKTIVER SCHUHLADEN BIEL (CH)"

    assert parser.supports(text), "Should support a provider prefix"

    result = parser.parse(text)
    assert result.service_type == "PostFinance Card Refund"
    assert result.provider == "Apple Pay"
    assert result.card_number == "XXXX4821"
    assert result.merchant == "FIKTIVER SCHUHLADEN BIEL"
    assert result.location == "CH"


def test_postfinance_card_refund_parser_with_foreign_currency():
    """PostFinanceCardRefundParser should skip a currency conversion segment."""
    parser = PostFinanceCardRefundParser()
    text = (
        "APPLE PAY GUTSCHRIFT POSTFINANCE CARD VOM 21.04.2025 EUR 20.00 ZUM KURS VON 0.9567 "
        "KARTEN NR. XXXX4821 FIKTIVER FAHRSCHEIN BERLIN DEUTSCHLAND"
    )

    assert parser.supports(text), "Should support foreign currency refunds"

    result = parser.parse(text)
    assert result.service_type == "PostFinance Card Refund"
    assert result.provider == "Apple Pay"
    assert result.card_number == "XXXX4821"
    assert result.merchant == "FIKTIVER FAHRSCHEIN BERLIN DEUTSCHLAND"
    assert result.location == ""


def test_efinance_purchase_parser_with_underscore_order_reference():
    """EFinancePurchaseParser should accept underscores in payment/order references."""
    parser = EFinancePurchaseParser()
    text = (
        "PF PAY KAUF/ONLINE-SHOPPING VOM 19.04.2025 FIKTIVE POST AG HTTPS://BEISPIEL.CH "
        "PAYMENT ID AB0CD0EF00GH0IJ0 BESTELLNUMMER MYS_AB0CD0EF00GH0I"
    )

    assert parser.supports(text), "Should support underscores in the order reference"

    result = parser.parse(text)
    assert result.merchant == "FIKTIVE POST AG"
    assert result.reference == "PAYMENT ID AB0CD0EF00GH0IJ0 BESTELLNUMMER MYS_AB0CD0EF00GH0I"


if __name__ == '__main__':
    test_card_purchase_parser_for_generic_card_purchase()
    test_card_purchase_parser_for_online_shopping()
    test_card_purchase_parser_for_foreign_currency()
    test_efinance_purchase_parser_without_card_number()
    test_cash_withdrawal_parser()
    test_credit_transfer_parser_salary_credit()
    test_credit_transfer_parser_sender_credit_with_iban()
    test_konto_transfer_parser_for_debit_transfer_to_iban()
    test_bank_package_fee_parser()
    test_cash_withdrawal_fee_parser()
    test_twint_send_parser_supports()
    test_twint_send_parser_parse()
    test_twint_send_parser_direct_supports()
    test_twint_send_parser_direct_parse()
    test_twint_send_parser_direct_parse_without_mitteilungen()
    test_twint_receive_parser_supports()
    test_twint_receive_parser_parse()
    test_twint_purchase_parser_parse()
    test_debit_direct_parser()
    test_payment_parser()
    test_standing_order_parser()
    test_postfinance_card_refund_parser()
    print("✓ All notification service parser tests passed")


def test_online_shopping_refund_parser_without_provider():
    """OnlineShoppingRefundParser should parse an online shopping refund with payment ID/order reference."""
    parser = OnlineShoppingRefundParser()
    text = (
        "GUTSCHRIFT ONLINE SHOPPING VOM 28.08.2026 FIKTIVE VERSAND AG "
        "N/A PAYMENT ID 260800000000000000 BESTELLNUMMER DP-P-00000000"
    )

    assert parser.supports(text), "Online shopping refund parser should support payment ID format"

    result = parser.parse(text)
    assert result.service_type == "Card Purchase"
    assert result.provider == ""
    assert result.transaction_type_detail == "Refund/Online Shopping"
    assert result.card_number == ""
    assert result.merchant == "FIKTIVE VERSAND AG"
    assert result.location == ""
    assert result.reference == "PAYMENT ID 260800000000000000 BESTELLNUMMER DP-P-00000000"


def test_online_shopping_refund_parser_with_provider():
    """OnlineShoppingRefundParser should keep a provider prefix such as 'PF PAY'."""
    parser = OnlineShoppingRefundParser()
    text = (
        "PF PAY GUTSCHRIFT ONLINE SHOPPING VOM 17.06.2026 FIKTIVER TICKET SHOP "
        "N/A PAYMENT ID 00000000-00000000 BESTELLNUMMER 000000000000"
    )

    assert parser.supports(text)

    result = parser.parse(text)
    assert result.provider == "Pf Pay"
    assert result.transaction_type_detail == "Refund/Online Shopping"
    assert result.merchant == "FIKTIVER TICKET SHOP"
    assert result.reference == "PAYMENT ID 00000000-00000000 BESTELLNUMMER 000000000000"


def test_online_shopping_refund_parser_does_not_support_purchase():
    """The refund parser must not claim the purchase notification handled by EFinancePurchaseParser."""
    parser = OnlineShoppingRefundParser()
    text = (
        "KAUF/ONLINE-SHOPPING VOM 19.01.2026 FIKTIVE VERSAND AG "
        "N/A PAYMENT ID 260100000000000000 BESTELLNUMMER DP-P-00000000"
    )

    assert not parser.supports(text)


def test_foreign_payment_parser():
    """ForeignPaymentParser should split bank, counterparty and sender reference at the IBAN."""
    parser = ForeignPaymentParser()
    text = (
        "AUSLANDZAHLUNG (SEPA) EUR 100.00 ZUM KURS VON 0.9336 "
        "FIKTIVE BANCA S.P.A. VIA FITTIZIA 8-20 41121 MODENA "
        "IT00X0000000000000000000000 FIKTIVA SAS VIA INVENTATA 121 80077 ISCHIA "
        "SENDER REFERENZ: FERIEN: ÜBERNACHTUNG 20260600000000000000000"
    )

    assert parser.supports(text), "Foreign payment parser should support the SEPA format"

    result = parser.parse(text)
    assert result.service_type == "Direct Debit"
    assert result.transaction_type_detail == "Foreign Payment"
    assert result.counterparty == "FIKTIVA SAS VIA INVENTATA 121 80077 ISCHIA"
    assert result.counterparty_iban == "IT00X0000000000000000000000"
    assert result.reference == (
        "SEPA EUR 100.00 ZUM KURS VON 0.9336 | "
        "FIKTIVE BANCA S.P.A. VIA FITTIZIA 8-20 41121 MODENA | "
        "FERIEN: ÜBERNACHTUNG 20260600000000000000000"
    )


def test_foreign_payment_parser_without_sender_reference():
    """A foreign payment without a sender reference keeps counterparty and bank intact."""
    parser = ForeignPaymentParser()
    text = (
        "AUSLANDZAHLUNG (SEPA) EUR 50.00 ZUM KURS VON 0.9500 "
        "FIKTIVE BANK AG FANTASIESTRASSE 1 10115 BERLIN "
        "DE00000000000000000000 FIKTIVER VERLAG GMBH ERFUNDENWEG 2 10115 BERLIN"
    )

    assert parser.supports(text)

    result = parser.parse(text)
    assert result.counterparty == "FIKTIVER VERLAG GMBH ERFUNDENWEG 2 10115 BERLIN"
    assert result.counterparty_iban == "DE00000000000000000000"
    assert result.reference == (
        "SEPA EUR 50.00 ZUM KURS VON 0.9500 | FIKTIVE BANK AG FANTASIESTRASSE 1 10115 BERLIN"
    )
