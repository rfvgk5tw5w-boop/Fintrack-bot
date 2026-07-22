from datetime import date, datetime
from collections import defaultdict
import calendar

import db
from utils import rupiah


def daily_report_text(session, user, day: date = None):
    day = day or date.today()
    trxs = db.daily_transactions(session, user.id, day)
    income = sum(t.amount for t in trxs if t.type == "income")
    expense = sum(t.amount for t in trxs if t.type == "expense")
    net = income - expense
    accounts = db.list_accounts(session, user.id)
    total_saldo = sum(a.balance for a in accounts)

    lines = [
        f"📅 *Laporan Harian - {day.strftime('%d %b %Y')}*",
        "",
        f"🟢 Pemasukan: {rupiah(income)}",
        f"🔴 Pengeluaran: {rupiah(expense)}",
        f"📊 Selisih: {rupiah(net)}",
        "",
        f"💰 Total Saldo Semua Akun: {rupiah(total_saldo)}",
    ]
    if not trxs:
        lines.append("\n_Tidak ada transaksi hari ini._")
    return "\n".join(lines)


def monthly_report_text(session, user, year: int, month: int):
    trxs = db.month_transactions(session, user.id, year, month)
    income_trxs = [t for t in trxs if t.type == "income"]
    expense_trxs = [t for t in trxs if t.type == "expense"]
    income = sum(t.amount for t in income_trxs)
    expense = sum(t.amount for t in expense_trxs)
    net = income - expense

    by_category = defaultdict(float)
    for t in expense_trxs:
        by_category[t.category or "Lainnya"] += t.amount

    accounts = db.list_accounts(session, user.id)
    total_saldo = sum(a.balance for a in accounts)

    debts = db.list_debts(session, user.id, type_="utang", only_open=True)
    receivables = db.list_debts(session, user.id, type_="piutang", only_open=True)
    total_utang = sum(d.remaining for d in debts)
    total_piutang = sum(d.remaining for d in receivables)

    month_name = calendar.month_name[month]
    lines = [
        f"📈 *Laporan Bulanan - {month_name} {year}*",
        "",
        "*Ringkasan Arus Kas*",
        f"🟢 Total Pemasukan: {rupiah(income)}",
        f"🔴 Total Pengeluaran: {rupiah(expense)}",
        f"📊 Selisih (Net): {rupiah(net)}",
        f"🔢 Jumlah Transaksi: {len(trxs)}",
        "",
        "*Saldo per Akun*",
    ]
    for a in accounts:
        lines.append(f"• {a.name} ({a.type}): {rupiah(a.balance)}")
    lines.append(f"*Total Saldo: {rupiah(total_saldo)}*")

    lines.append("")
    lines.append("*Pengeluaran per Kategori*")
    if by_category:
        for cat, amt in sorted(by_category.items(), key=lambda x: -x[1]):
            pct = (amt / expense * 100) if expense else 0
            lines.append(f"• {cat}: {rupiah(amt)} ({pct:.0f}%)")
    else:
        lines.append("_Tidak ada pengeluaran bulan ini._")

    lines.append("")
    lines.append("*Utang Piutang (masih berjalan)*")
    lines.append(f"🔴 Total Utang (saya berutang): {rupiah(total_utang)}")
    for d in debts:
        lines.append(f"  - {d.person}: {rupiah(d.remaining)}")
    lines.append(f"🟢 Total Piutang (org berutang ke saya): {rupiah(total_piutang)}")
    for d in receivables:
        lines.append(f"  - {d.person}: {rupiah(d.remaining)}")

    net_worth = total_saldo + total_piutang - total_utang
    lines.append("")
    lines.append(f"💎 *Estimasi Kekayaan Bersih: {rupiah(net_worth)}*")

    return "\n".join(lines)
