from datetime import date, datetime
from collections import defaultdict
import calendar
import io

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

import db
import config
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
        f"Woy {config.PARTNER_NICKNAME}! 📅 *Laporan Harian - {day.strftime('%d %b %Y')}*",
        "",
        f"🟢 Pemasukan: {rupiah(income)}",
        f"🔴 Pengeluaran: {rupiah(expense)}",
        f"📊 Selisih: {rupiah(net)}",
        "",
        f"💰 Total Saldo Semua Akun: {rupiah(total_saldo)}",
    ]
    if not trxs:
        lines.append("\n_Gak ada transaksi hari ini, anak baik~ 😌_")
    else:
        lines.append("\n_Segitu aja jajannya hari ini, jangan kalap ya 😝_")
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
        f"Woy {config.PARTNER_NICKNAME}! 📈 *Laporan Bulanan - {month_name} {year}*",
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

    categories = {c.name: c.budget for c in db.list_categories(session, user.id)}

    lines.append("")
    lines.append("*Pengeluaran per Kategori*")
    if by_category:
        for cat, amt in sorted(by_category.items(), key=lambda x: -x[1]):
            pct = (amt / expense * 100) if expense else 0
            budget = categories.get(cat, 0)
            if budget > 0:
                budget_pct = amt / budget * 100
                flag = " ⚠️ OVER BUDGET" if amt > budget else ""
                lines.append(f"• {cat}: {rupiah(amt)} ({pct:.0f}% dari total) | Budget: {rupiah(budget)} ({budget_pct:.0f}%){flag}")
            else:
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


def category_pie_chart(session, user, year, month):
    """Pie chart pengeluaran per kategori. Return BytesIO PNG atau None kalau kosong."""
    trxs = db.month_transactions(session, user.id, year, month)
    expense_trxs = [t for t in trxs if t.type == "expense"]
    if not expense_trxs:
        return None
    by_cat = defaultdict(float)
    for t in expense_trxs:
        by_cat[t.category or "Lainnya"] += t.amount

    labels = list(by_cat.keys())
    values = list(by_cat.values())
    fig, ax = plt.subplots(figsize=(5, 5))
    ax.pie(values, labels=labels, autopct="%1.0f%%", startangle=90)
    ax.set_title(f"Pengeluaran per Kategori - {calendar.month_name[month]} {year}")
    buf = io.BytesIO()
    fig.savefig(buf, format="png", bbox_inches="tight")
    plt.close(fig)
    buf.seek(0)
    return buf


def cashflow_bar_chart(session, user, year, month):
    """Bar chart arus kas harian (pemasukan vs pengeluaran). Return BytesIO PNG atau None."""
    trxs = db.month_transactions(session, user.id, year, month)
    daily_income = defaultdict(float)
    daily_expense = defaultdict(float)
    for t in trxs:
        d = t.created_at.day
        if t.type == "income":
            daily_income[d] += t.amount
        elif t.type == "expense":
            daily_expense[d] += t.amount

    days = sorted(set(list(daily_income.keys()) + list(daily_expense.keys())))
    if not days:
        return None
    income_vals = [daily_income.get(d, 0) for d in days]
    expense_vals = [-daily_expense.get(d, 0) for d in days]

    fig, ax = plt.subplots(figsize=(8, 4))
    ax.bar(days, income_vals, label="Pemasukan", color="#2ecc71")
    ax.bar(days, expense_vals, label="Pengeluaran", color="#e74c3c")
    ax.axhline(0, color="black", linewidth=0.6)
    ax.set_xlabel("Tanggal")
    ax.set_title(f"Arus Kas Harian - {calendar.month_name[month]} {year}")
    ax.legend()
    buf = io.BytesIO()
    fig.savefig(buf, format="png", bbox_inches="tight")
    plt.close(fig)
    buf.seek(0)
    return buf
