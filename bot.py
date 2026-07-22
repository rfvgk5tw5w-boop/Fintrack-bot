import logging
from datetime import date, datetime, timedelta

from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application, CommandHandler, MessageHandler, CallbackQueryHandler,
    ContextTypes, filters,
)
from telegram.constants import ParseMode
import pytz

import config
import db
import reports
from utils import rupiah, parse_quick_entry

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("fintrack")

TZ = pytz.timezone(config.TIMEZONE)

ACC_ICON = {"cash": "💵", "bank": "🏦", "ewallet": "📱"}


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def main_menu_kb():
    kb = [
        [InlineKeyboardButton("💰 Saldo", callback_data="menu_saldo"),
         InlineKeyboardButton("🏦 Akun", callback_data="menu_akun")],
        [InlineKeyboardButton("🤝 Utang Piutang", callback_data="menu_utang"),
         InlineKeyboardButton("📊 Laporan", callback_data="menu_laporan")],
        [InlineKeyboardButton("📁 Kategori", callback_data="menu_kategori")],
    ]
    return InlineKeyboardMarkup(kb)


def accounts_kb(accounts, prefix):
    kb = []
    for a in accounts:
        icon = ACC_ICON.get(a.type, "💳")
        kb.append([InlineKeyboardButton(f"{icon} {a.name} ({rupiah(a.balance)})",
                                          callback_data=f"{prefix}:{a.id}")])
    return kb


async def get_session_user(update: Update, session):
    tg_user = update.effective_user
    return db.get_or_create_user(session, tg_user.id, tg_user.first_name or "")


# ---------------------------------------------------------------------------
# Basic commands
# ---------------------------------------------------------------------------

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    session = db.SessionLocal()
    user = await get_session_user(update, session)
    session.close()
    text = (
        "Halo Sayangku, Ungu Yumna Nabila💜\n"
        "Aku buat bot ini untuk catat keuangan kita, semoga ini berguna ya sayang🫶\n\n"
        "Kita bisa catat transaksi disini sayang, contohnya gini:\n"
        "-25rb Shopee food → makan pengeluaran\n"
        "+5jt gajian → gaji pemasukan\n\n"
        "Kamu juga bisa pisahin saldo bank, e-wallet, cash atau apapun tinggal diatur aja ya sayang\n"
        "Nanti kita bisa dapet laporan harian tiap jam 9 malam, sama laporan bulanan tiap tanggal 1\n\n"
        "Love you sayangkuu cintakuu💞"
    )
    await update.message.reply_text(text, parse_mode=ParseMode.MARKDOWN, reply_markup=main_menu_kb())


async def menu_command(update, context):
    await update.message.reply_text("Menu utama:", reply_markup=main_menu_kb())


# ---------------------------------------------------------------------------
# Quick transaction entry
# ---------------------------------------------------------------------------

async def text_router(update: Update, context: ContextTypes.DEFAULT_TYPE):
    state = context.user_data.get("state")
    text = update.message.text.strip()

    if state:
        await handle_stateful_input(update, context, state, text)
        return

    parsed = parse_quick_entry(text)
    if not parsed:
        await update.message.reply_text(
            "Format gak dikenali. Contoh: `-15rb kopi` atau `+2jt gaji`",
            parse_mode=ParseMode.MARKDOWN,
        )
        return

    trx_type, amount, desc = parsed
    session = db.SessionLocal()
    user = await get_session_user(update, session)
    accounts = db.list_accounts(session, user.id)
    session.close()

    if not accounts:
        await update.message.reply_text("Belum ada akun. Buat dulu lewat menu 🏦 Akun.")
        return

    context.user_data["pending_trx"] = {"type": trx_type, "amount": amount, "desc": desc}
    label = "🟢 Pemasukan" if trx_type == "income" else "🔴 Pengeluaran"
    kb = accounts_kb(accounts, "qacc")
    await update.message.reply_text(
        f"{label} {rupiah(amount)} - {desc}\nPilih akun:",
        reply_markup=InlineKeyboardMarkup(kb),
    )


async def on_quick_account_chosen(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    account_id = int(query.data.split(":")[1])
    pending = context.user_data.pop("pending_trx", None)
    if not pending:
        await query.edit_message_text("Sesi transaksi sudah kadaluarsa, coba ketik ulang.")
        return

    session = db.SessionLocal()
    user = await get_session_user(update, session)

    if pending["type"] == "expense":
        category = db.find_category_for_text(session, user.id, pending["desc"])
    else:
        category = "Pemasukan"

    db.add_transaction(session, user.id, account_id, pending["type"], pending["amount"],
                        category=category, note=pending["desc"])
    acc = db.get_account(session, account_id)
    label = "🟢 Pemasukan" if pending["type"] == "income" else "🔴 Pengeluaran"
    icon = ACC_ICON.get(acc.type, "💳")
    text = (
        f"✅ Sip, dicatat! {label} {rupiah(pending['amount'])} - {pending['desc']} ({category})\n"
        f"{icon} {acc.name}: {rupiah(acc.balance)}"
    )
    if pending["type"] == "expense":
        text += f"\n\nJangan boros-boros ya {config.PARTNER_NICKNAME} say 😝"

    if pending["type"] == "expense":
        cats = {c.name: c.budget for c in db.list_categories(session, user.id)}
        budget = cats.get(category, 0)
        if budget > 0:
            today = date.today()
            spent = db.category_spend_this_month(session, user.id, category, today.year, today.month)
            pct = spent / budget * 100
            if spent > budget:
                text += f"\n\n⚠️ Budget '{category}' sudah lewat! Terpakai {rupiah(spent)} dari {rupiah(budget)} ({pct:.0f}%)"
            elif pct >= 80:
                text += f"\n\n⚠️ Budget '{category}' sudah {pct:.0f}% terpakai ({rupiah(spent)} / {rupiah(budget)})"

    session.close()
    await query.edit_message_text(text)


# ---------------------------------------------------------------------------
# Accounts menu
# ---------------------------------------------------------------------------

async def menu_akun(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    session = db.SessionLocal()
    user = await get_session_user(update, session)
    accounts = db.list_accounts(session, user.id)
    session.close()

    kb = [[InlineKeyboardButton(f"{ACC_ICON.get(a.type,'💳')} {a.name}: {rupiah(a.balance)}",
                                  callback_data="noop")] for a in accounts]
    kb.append([InlineKeyboardButton("➕ Tambah Akun", callback_data="acc_add")])
    kb.append([InlineKeyboardButton("⬅️ Kembali", callback_data="menu_back")])
    await query.edit_message_text("🏦 *Daftar Akun*", parse_mode=ParseMode.MARKDOWN,
                                    reply_markup=InlineKeyboardMarkup(kb))


async def acc_add_start(update, context):
    query = update.callback_query
    await query.answer()
    kb = [
        [InlineKeyboardButton("💵 Cash/Tunai", callback_data="acctype:cash")],
        [InlineKeyboardButton("🏦 Bank", callback_data="acctype:bank")],
        [InlineKeyboardButton("📱 E-wallet", callback_data="acctype:ewallet")],
    ]
    await query.edit_message_text("Pilih jenis akun baru:", reply_markup=InlineKeyboardMarkup(kb))


async def acc_type_chosen(update, context):
    query = update.callback_query
    await query.answer()
    acc_type = query.data.split(":")[1]
    context.user_data["state"] = "add_account_name"
    context.user_data["new_account_type"] = acc_type
    await query.edit_message_text("Ketik nama akunnya (contoh: BCA, GoPay, Dompet Jajan):")


# ---------------------------------------------------------------------------
# Kategori & Budget
# ---------------------------------------------------------------------------

async def menu_kategori(update, context):
    query = update.callback_query
    await query.answer()
    session = db.SessionLocal()
    user = await get_session_user(update, session)
    cats = db.list_categories(session, user.id)
    session.close()

    kb = []
    lines = ["📁 *Kategori & Budget*", "", "_Tips: kalau teks transaksi cepatmu mengandung nama kategori, otomatis kecatat ke kategori itu. Contoh kategori 'Makan' cocok utk teks '-15rb makan siang'._", ""]
    if not cats:
        lines.append("_Belum ada kategori custom, semua masuk 'Lainnya'._")
    for c in cats:
        budget_txt = rupiah(c.budget) if c.budget > 0 else "tanpa batas"
        lines.append(f"• {c.name} — budget: {budget_txt}")
        kb.append([InlineKeyboardButton(f"🗑 Hapus {c.name}", callback_data=f"cat_del:{c.id}")])
    kb.append([InlineKeyboardButton("➕ Tambah Kategori", callback_data="cat_add")])
    kb.append([InlineKeyboardButton("⬅️ Kembali", callback_data="menu_back")])
    await query.edit_message_text("\n".join(lines), parse_mode=ParseMode.MARKDOWN,
                                    reply_markup=InlineKeyboardMarkup(kb))


async def cat_add_start(update, context):
    query = update.callback_query
    await query.answer()
    context.user_data["state"] = "category_name"
    await query.edit_message_text("Ketik nama kategori baru (contoh: Makan, Transport, Belanja):")


async def cat_delete(update, context):
    query = update.callback_query
    await query.answer()
    cat_id = int(query.data.split(":")[1])
    session = db.SessionLocal()
    db.delete_category(session, cat_id)
    session.close()
    await menu_kategori(update, context)


async def budget_command(update, context):
    session = db.SessionLocal()
    user = await get_session_user(update, session)
    cats = db.list_categories(session, user.id)
    today = date.today()
    if not cats:
        session.close()
        await update.message.reply_text("Belum ada kategori dengan budget. Bikin dulu lewat menu 📁 Kategori.")
        return
    lines = [f"📁 *Status Budget - {today.strftime('%B %Y')}*", ""]
    for c in cats:
        if c.budget <= 0:
            continue
        spent = db.category_spend_this_month(session, user.id, c.name, today.year, today.month)
        pct = spent / c.budget * 100
        flag = "⚠️" if spent > c.budget else ("🟡" if pct >= 80 else "🟢")
        lines.append(f"{flag} {c.name}: {rupiah(spent)} / {rupiah(c.budget)} ({pct:.0f}%)")
    session.close()
    if len(lines) == 2:
        lines.append("_Belum ada kategori yang diset budget-nya._")
    await update.message.reply_text("\n".join(lines), parse_mode=ParseMode.MARKDOWN)


# ---------------------------------------------------------------------------
# Saldo
# ---------------------------------------------------------------------------

async def menu_saldo(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    session = db.SessionLocal()
    user = await get_session_user(update, session)
    accounts = db.list_accounts(session, user.id)
    total = sum(a.balance for a in accounts)
    session.close()

    lines = ["💰 *Saldo Kamu*", ""]
    for a in accounts:
        icon = ACC_ICON.get(a.type, "💳")
        lines.append(f"{icon} {a.name}: {rupiah(a.balance)}")
    lines.append("")
    lines.append(f"*Total: {rupiah(total)}*")
    kb = [[InlineKeyboardButton("⬅️ Kembali", callback_data="menu_back")]]
    await query.edit_message_text("\n".join(lines), parse_mode=ParseMode.MARKDOWN,
                                    reply_markup=InlineKeyboardMarkup(kb))


# ---------------------------------------------------------------------------
# Utang Piutang
# ---------------------------------------------------------------------------

async def menu_utang(update, context):
    query = update.callback_query
    await query.answer()
    kb = [
        [InlineKeyboardButton("➕ Saya Berutang", callback_data="debt_add:utang"),
         InlineKeyboardButton("➕ Org Berutang ke Saya", callback_data="debt_add:piutang")],
        [InlineKeyboardButton("📋 Daftar Utang", callback_data="debt_list:utang"),
         InlineKeyboardButton("📋 Daftar Piutang", callback_data="debt_list:piutang")],
        [InlineKeyboardButton("⬅️ Kembali", callback_data="menu_back")],
    ]
    await query.edit_message_text("🤝 *Utang Piutang*", parse_mode=ParseMode.MARKDOWN,
                                    reply_markup=InlineKeyboardMarkup(kb))


async def debt_add_start(update, context):
    query = update.callback_query
    await query.answer()
    debt_type = query.data.split(":")[1]
    context.user_data["state"] = "debt_person"
    context.user_data["new_debt_type"] = debt_type
    label = "kamu berutang ke siapa" if debt_type == "utang" else "siapa yang berutang ke kamu"
    await query.edit_message_text(f"Ketik nama orangnya ({label}):")


async def debt_list(update, context):
    query = update.callback_query
    await query.answer()
    debt_type = query.data.split(":")[1]
    session = db.SessionLocal()
    user = await get_session_user(update, session)
    debts = db.list_debts(session, user.id, type_=debt_type)
    session.close()

    title = "Daftar Utang (saya berutang)" if debt_type == "utang" else "Daftar Piutang (org berutang ke saya)"
    kb = []
    lines = [f"📋 *{title}*", ""]
    if not debts:
        lines.append("_Tidak ada data._")
    for d in debts:
        lines.append(f"• {d.person}: {rupiah(d.remaining)} / {rupiah(d.amount)}")
        kb.append([InlineKeyboardButton(f"💸 Bayar - {d.person}", callback_data=f"debt_pay:{d.id}")])
    kb.append([InlineKeyboardButton("⬅️ Kembali", callback_data="menu_utang")])
    await query.edit_message_text("\n".join(lines), parse_mode=ParseMode.MARKDOWN,
                                    reply_markup=InlineKeyboardMarkup(kb))


async def debt_pay_start(update, context):
    query = update.callback_query
    await query.answer()
    debt_id = int(query.data.split(":")[1])
    context.user_data["state"] = "debt_pay_amount"
    context.user_data["pay_debt_id"] = debt_id
    await query.edit_message_text("Ketik jumlah pembayaran (angka saja, contoh: 100000):")


# ---------------------------------------------------------------------------
# Transfer
# ---------------------------------------------------------------------------

async def transfer_start(update, context):
    session = db.SessionLocal()
    user = await get_session_user(update, session)
    accounts = db.list_accounts(session, user.id)
    session.close()
    if len(accounts) < 2:
        await update.message.reply_text("Minimal butuh 2 akun untuk transfer. Tambah akun dulu ya.")
        return
    kb = accounts_kb(accounts, "trf_from")
    await update.message.reply_text("Transfer DARI akun mana?", reply_markup=InlineKeyboardMarkup(kb))


async def transfer_from_chosen(update, context):
    query = update.callback_query
    await query.answer()
    from_id = int(query.data.split(":")[1])
    context.user_data["transfer_from"] = from_id
    session = db.SessionLocal()
    user = await get_session_user(update, session)
    accounts = [a for a in db.list_accounts(session, user.id) if a.id != from_id]
    session.close()
    kb = accounts_kb(accounts, "trf_to")
    await query.edit_message_text("Transfer KE akun mana?", reply_markup=InlineKeyboardMarkup(kb))


async def transfer_to_chosen(update, context):
    query = update.callback_query
    await query.answer()
    to_id = int(query.data.split(":")[1])
    context.user_data["transfer_to"] = to_id
    context.user_data["state"] = "transfer_amount"
    await query.edit_message_text("Ketik jumlah transfer (angka saja, contoh: 100000):")


# ---------------------------------------------------------------------------
# Laporan
# ---------------------------------------------------------------------------

async def menu_laporan(update, context):
    query = update.callback_query
    await query.answer()
    kb = [
        [InlineKeyboardButton("📅 Harian", callback_data="lap_harian"),
         InlineKeyboardButton("📈 Bulanan", callback_data="lap_bulanan")],
        [InlineKeyboardButton("⬅️ Kembali", callback_data="menu_back")],
    ]
    await query.edit_message_text("📊 Pilih laporan:", reply_markup=InlineKeyboardMarkup(kb))


async def laporan_harian_cb(update, context):
    query = update.callback_query
    await query.answer()
    session = db.SessionLocal()
    user = await get_session_user(update, session)
    text = reports.daily_report_text(session, user, date.today())
    session.close()
    kb = [[InlineKeyboardButton("⬅️ Kembali", callback_data="menu_laporan")]]
    await query.edit_message_text(text, parse_mode=ParseMode.MARKDOWN, reply_markup=InlineKeyboardMarkup(kb))


async def laporan_bulanan_cb(update, context):
    query = update.callback_query
    await query.answer()
    today = date.today()
    session = db.SessionLocal()
    user = await get_session_user(update, session)
    text = reports.monthly_report_text(session, user, today.year, today.month)
    pie = reports.category_pie_chart(session, user, today.year, today.month)
    bar = reports.cashflow_bar_chart(session, user, today.year, today.month)
    session.close()
    kb = [[InlineKeyboardButton("⬅️ Kembali", callback_data="menu_laporan")]]
    await query.edit_message_text(text, parse_mode=ParseMode.MARKDOWN, reply_markup=InlineKeyboardMarkup(kb))
    if pie:
        await context.bot.send_photo(update.effective_chat.id, pie, caption="Distribusi pengeluaran per kategori")
    if bar:
        await context.bot.send_photo(update.effective_chat.id, bar, caption="Arus kas harian")


async def menu_back(update, context):
    query = update.callback_query
    await query.answer()
    await query.edit_message_text("Menu utama:", reply_markup=main_menu_kb())


async def noop(update, context):
    await update.callback_query.answer()


# ---------------------------------------------------------------------------
# Stateful text input (multi-step flows)
# ---------------------------------------------------------------------------

async def handle_stateful_input(update, context, state, text):
    session = db.SessionLocal()
    user = await get_session_user(update, session)

    if state == "add_account_name":
        context.user_data["new_account_name"] = text
        context.user_data["state"] = "add_account_balance"
        session.close()
        await update.message.reply_text("Saldo awal berapa? (angka saja, ketik 0 kalau belum ada)")
        return

    if state == "add_account_balance":
        try:
            balance = float(text.replace(".", "").replace(",", ""))
        except ValueError:
            session.close()
            await update.message.reply_text("Masukin angka ya, contoh: 500000")
            return
        acc = db.create_account(session, user.id, context.user_data.pop("new_account_name"),
                                  context.user_data.pop("new_account_type"))
        acc.balance = balance
        session.commit()
        context.user_data.pop("state", None)
        session.close()
        await update.message.reply_text(f"✅ Akun '{acc.name}' dibuat dengan saldo {rupiah(balance)}.",
                                          reply_markup=main_menu_kb())
        return

    if state == "category_name":
        context.user_data["new_category_name"] = text
        context.user_data["state"] = "category_budget"
        session.close()
        await update.message.reply_text("Batas budget bulanan berapa? (angka saja, ketik 0 kalau tanpa batas)")
        return

    if state == "category_budget":
        try:
            budget = float(text.replace(".", "").replace(",", ""))
        except ValueError:
            session.close()
            await update.message.reply_text("Masukin angka ya, contoh: 1000000 atau 0 kalau tanpa batas")
            return
        name = context.user_data.pop("new_category_name")
        db.create_category(session, user.id, name, budget)
        context.user_data.pop("state", None)
        session.close()
        budget_txt = rupiah(budget) if budget > 0 else "tanpa batas"
        await update.message.reply_text(f"✅ Kategori '{name}' dibuat, budget {budget_txt}.",
                                          reply_markup=main_menu_kb())
        return

    if state == "debt_person":
        context.user_data["new_debt_person"] = text
        context.user_data["state"] = "debt_amount"
        session.close()
        await update.message.reply_text("Jumlahnya berapa? (angka saja)")
        return

    if state == "debt_amount":
        try:
            amount = float(text.replace(".", "").replace(",", ""))
        except ValueError:
            session.close()
            await update.message.reply_text("Masukin angka ya, contoh: 200000")
            return
        d = db.add_debt(session, user.id, context.user_data.pop("new_debt_type"),
                          context.user_data.pop("new_debt_person"), amount)
        context.user_data.pop("state", None)
        session.close()
        label = "Utang" if d.type == "utang" else "Piutang"
        await update.message.reply_text(f"✅ {label} ke {d.person} sebesar {rupiah(amount)} dicatat.",
                                          reply_markup=main_menu_kb())
        return

    if state == "debt_pay_amount":
        try:
            amount = float(text.replace(".", "").replace(",", ""))
        except ValueError:
            session.close()
            await update.message.reply_text("Masukin angka ya, contoh: 50000")
            return
        debt_id = context.user_data.pop("pay_debt_id")
        d = db.pay_debt(session, debt_id, amount)
        context.user_data.pop("state", None)
        status = "LUNAS ✅" if d.is_paid else f"sisa {rupiah(d.remaining)}"
        session.close()
        await update.message.reply_text(f"✅ Pembayaran {rupiah(amount)} dicatat untuk {d.person}. Status: {status}",
                                          reply_markup=main_menu_kb())
        return

    if state == "transfer_amount":
        try:
            amount = float(text.replace(".", "").replace(",", ""))
        except ValueError:
            session.close()
            await update.message.reply_text("Masukin angka ya, contoh: 100000")
            return
        from_id = context.user_data.pop("transfer_from")
        to_id = context.user_data.pop("transfer_to")
        db.transfer_between(session, user.id, from_id, to_id, amount)
        from_acc = db.get_account(session, from_id)
        to_acc = db.get_account(session, to_id)
        context.user_data.pop("state", None)
        text_out = (f"✅ Transfer {rupiah(amount)} dari {from_acc.name} ke {to_acc.name} berhasil.\n"
                    f"{from_acc.name}: {rupiah(from_acc.balance)}\n"
                    f"{to_acc.name}: {rupiah(to_acc.balance)}")
        session.close()
        await update.message.reply_text(text_out, reply_markup=main_menu_kb())
        return

    session.close()


# ---------------------------------------------------------------------------
# Scheduled jobs
# ---------------------------------------------------------------------------

async def job_daily_report(context: ContextTypes.DEFAULT_TYPE):
    session = db.SessionLocal()
    users = db.all_users(session)
    for user in users:
        if not user.daily_report_on:
            continue
        text = reports.daily_report_text(session, user, date.today())
        try:
            await context.bot.send_message(user.telegram_id, text, parse_mode=ParseMode.MARKDOWN)
        except Exception as e:
            log.warning(f"Gagal kirim laporan harian ke {user.telegram_id}: {e}")
    session.close()


async def job_monthly_report(context: ContextTypes.DEFAULT_TYPE):
    session = db.SessionLocal()
    users = db.all_users(session)
    today = date.today()
    prev_month_last_day = today.replace(day=1) - timedelta(days=1)
    for user in users:
        if not user.monthly_report_on:
            continue
        text = reports.monthly_report_text(session, user, prev_month_last_day.year, prev_month_last_day.month)
        pie = reports.category_pie_chart(session, user, prev_month_last_day.year, prev_month_last_day.month)
        bar = reports.cashflow_bar_chart(session, user, prev_month_last_day.year, prev_month_last_day.month)
        try:
            await context.bot.send_message(user.telegram_id, text, parse_mode=ParseMode.MARKDOWN)
            if pie:
                await context.bot.send_photo(user.telegram_id, pie, caption="Distribusi pengeluaran per kategori")
            if bar:
                await context.bot.send_photo(user.telegram_id, bar, caption="Arus kas harian")
        except Exception as e:
            log.warning(f"Gagal kirim laporan bulanan ke {user.telegram_id}: {e}")
    session.close()


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    db.init_db()
    app = Application.builder().token(config.BOT_TOKEN).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("menu", menu_command))
    app.add_handler(CommandHandler("transfer", transfer_start))
    app.add_handler(CommandHandler("budget", budget_command))

    app.add_handler(CallbackQueryHandler(on_quick_account_chosen, pattern=r"^qacc:"))
    app.add_handler(CallbackQueryHandler(menu_kategori, pattern=r"^menu_kategori$"))
    app.add_handler(CallbackQueryHandler(cat_add_start, pattern=r"^cat_add$"))
    app.add_handler(CallbackQueryHandler(cat_delete, pattern=r"^cat_del:"))
    app.add_handler(CallbackQueryHandler(menu_akun, pattern=r"^menu_akun$"))
    app.add_handler(CallbackQueryHandler(acc_add_start, pattern=r"^acc_add$"))
    app.add_handler(CallbackQueryHandler(acc_type_chosen, pattern=r"^acctype:"))
    app.add_handler(CallbackQueryHandler(menu_saldo, pattern=r"^menu_saldo$"))
    app.add_handler(CallbackQueryHandler(menu_utang, pattern=r"^menu_utang$"))
    app.add_handler(CallbackQueryHandler(debt_add_start, pattern=r"^debt_add:"))
    app.add_handler(CallbackQueryHandler(debt_list, pattern=r"^debt_list:"))
    app.add_handler(CallbackQueryHandler(debt_pay_start, pattern=r"^debt_pay:"))
    app.add_handler(CallbackQueryHandler(transfer_from_chosen, pattern=r"^trf_from:"))
    app.add_handler(CallbackQueryHandler(transfer_to_chosen, pattern=r"^trf_to:"))
    app.add_handler(CallbackQueryHandler(menu_laporan, pattern=r"^menu_laporan$"))
    app.add_handler(CallbackQueryHandler(laporan_harian_cb, pattern=r"^lap_harian$"))
    app.add_handler(CallbackQueryHandler(laporan_bulanan_cb, pattern=r"^lap_bulanan$"))
    app.add_handler(CallbackQueryHandler(menu_back, pattern=r"^menu_back$"))
    app.add_handler(CallbackQueryHandler(noop, pattern=r"^noop$"))

    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, text_router))

    jq = app.job_queue
    jq.run_daily(job_daily_report,
                 time=datetime.strptime(f"{config.DAILY_REPORT_HOUR}:{config.DAILY_REPORT_MINUTE}", "%H:%M").time().replace(tzinfo=TZ))
    jq.run_monthly(job_monthly_report,
                   when=datetime.strptime(f"{config.MONTHLY_REPORT_HOUR}:00", "%H:%M").time().replace(tzinfo=TZ),
                   day=config.MONTHLY_REPORT_DAY)

    log.info("Bot berjalan...")
    app.run_polling()


if __name__ == "__main__":
    main()
