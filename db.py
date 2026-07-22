from datetime import datetime, date
from sqlalchemy import (
    create_engine, Column, Integer, BigInteger, String, Float, DateTime,
    ForeignKey, Boolean, Date, func
)
from sqlalchemy.orm import declarative_base, relationship, sessionmaker
import config

engine = create_engine(config.DATABASE_URL, echo=False, future=True)
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False, future=True)
Base = declarative_base()


class User(Base):
    __tablename__ = "users"
    id = Column(Integer, primary_key=True)
    telegram_id = Column(BigInteger, unique=True, nullable=False)
    name = Column(String, default="")
    daily_report_on = Column(Boolean, default=True)
    monthly_report_on = Column(Boolean, default=True)
    last_account_id = Column(Integer, nullable=True)

    accounts = relationship("Account", back_populates="user")
    transactions = relationship("Transaction", back_populates="user")
    debts = relationship("Debt", back_populates="user")


class Account(Base):
    __tablename__ = "accounts"
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"))
    name = Column(String, nullable=False)
    type = Column(String, default="ewallet")  # cash, bank, ewallet
    balance = Column(Float, default=0)
    is_deleted = Column(Boolean, default=False)

    user = relationship("User", back_populates="accounts")


class Transaction(Base):
    __tablename__ = "transactions"
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"))
    account_id = Column(Integer, ForeignKey("accounts.id"))
    type = Column(String)  # income, expense, transfer_out, transfer_in
    amount = Column(Float)
    category = Column(String, default="")
    note = Column(String, default="")
    created_at = Column(DateTime, default=datetime.utcnow)

    user = relationship("User", back_populates="transactions")
    account = relationship("Account")


class Category(Base):
    __tablename__ = "categories"
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"))
    name = Column(String, nullable=False)
    budget = Column(Float, default=0)  # 0 = tanpa batas budget


class Debt(Base):
    __tablename__ = "debts"
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"))
    type = Column(String)  # utang (saya berutang), piutang (org berutang ke saya)
    person = Column(String)
    amount = Column(Float)
    remaining = Column(Float)
    note = Column(String, default="")
    is_paid = Column(Boolean, default=False)
    created_at = Column(DateTime, default=datetime.utcnow)

    user = relationship("User", back_populates="debts")


def init_db():
    Base.metadata.create_all(engine)


# ---------- Helper functions ----------

def get_or_create_user(session, telegram_id, name=""):
    user = session.query(User).filter_by(telegram_id=telegram_id).first()
    if not user:
        user = User(telegram_id=telegram_id, name=name)
        session.add(user)
        session.commit()
        cash = Account(user_id=user.id, name="Tunai", type="cash", balance=0)
        session.add(cash)
        session.commit()
        user.last_account_id = cash.id
        session.commit()
    return user


def list_accounts(session, user_id):
    return session.query(Account).filter_by(user_id=user_id, is_deleted=False).all()


def get_account(session, account_id):
    return session.query(Account).filter_by(id=account_id).first()


def create_account(session, user_id, name, type_):
    acc = Account(user_id=user_id, name=name, type=type_, balance=0)
    session.add(acc)
    session.commit()
    return acc


def add_transaction(session, user_id, account_id, type_, amount, category="", note=""):
    acc = get_account(session, account_id)
    if type_ == "income" or type_ == "transfer_in":
        acc.balance += amount
    else:
        acc.balance -= amount
    trx = Transaction(user_id=user_id, account_id=account_id, type=type_,
                       amount=amount, category=category, note=note)
    session.add(trx)
    user = session.query(User).filter_by(id=user_id).first()
    user.last_account_id = account_id
    session.commit()
    return trx


def transfer_between(session, user_id, from_id, to_id, amount, note=""):
    add_transaction(session, user_id, from_id, "transfer_out", amount, "Transfer", note)
    add_transaction(session, user_id, to_id, "transfer_in", amount, "Transfer", note)


def add_debt(session, user_id, type_, person, amount, note=""):
    d = Debt(user_id=user_id, type=type_, person=person, amount=amount,
              remaining=amount, note=note)
    session.add(d)
    session.commit()
    return d


def pay_debt(session, debt_id, amount):
    d = session.query(Debt).filter_by(id=debt_id).first()
    d.remaining -= amount
    if d.remaining <= 0:
        d.remaining = 0
        d.is_paid = True
    session.commit()
    return d


def list_debts(session, user_id, type_=None, only_open=True):
    q = session.query(Debt).filter_by(user_id=user_id)
    if type_:
        q = q.filter_by(type=type_)
    if only_open:
        q = q.filter_by(is_paid=False)
    return q.order_by(Debt.created_at.desc()).all()


def daily_transactions(session, user_id, day: date):
    start = datetime(day.year, day.month, day.day)
    end = datetime(day.year, day.month, day.day, 23, 59, 59)
    return session.query(Transaction).filter(
        Transaction.user_id == user_id,
        Transaction.created_at >= start,
        Transaction.created_at <= end,
    ).all()


def month_transactions(session, user_id, year, month):
    start = datetime(year, month, 1)
    if month == 12:
        end = datetime(year + 1, 1, 1)
    else:
        end = datetime(year, month + 1, 1)
    return session.query(Transaction).filter(
        Transaction.user_id == user_id,
        Transaction.created_at >= start,
        Transaction.created_at < end,
    ).all()


def all_users(session):
    return session.query(User).all()


# ---------- Category helpers ----------

def list_categories(session, user_id):
    return session.query(Category).filter_by(user_id=user_id).order_by(Category.name).all()


def create_category(session, user_id, name, budget=0):
    cat = Category(user_id=user_id, name=name, budget=budget)
    session.add(cat)
    session.commit()
    return cat


def delete_category(session, category_id):
    cat = session.query(Category).filter_by(id=category_id).first()
    if cat:
        session.delete(cat)
        session.commit()


def find_category_for_text(session, user_id, text):
    """Cocokkan teks quick-entry ke nama kategori yang sudah dibuat user (substring match).
    Kalau tidak ada yang cocok, balikin 'Lainnya'.
    """
    text_lower = text.lower()
    for cat in list_categories(session, user_id):
        if cat.name.lower() in text_lower:
            return cat.name
    return "Lainnya"


def category_spend_this_month(session, user_id, category_name, year, month):
    trxs = month_transactions(session, user_id, year, month)
    return sum(t.amount for t in trxs if t.type == "expense" and t.category == category_name)
