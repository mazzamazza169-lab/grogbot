"""Обёртка над T-Bank Invest API. Сама выбирает sandbox или prod."""

from dataclasses import dataclass
from typing import List, Optional


@dataclass
class AccountInfo:
    id: str
    name: str
    type: str
    is_sandbox: bool


class BrokerClient:
    def __init__(self, token: str, is_sandbox: Optional[bool] = None):
        self.token = token
        self.is_sandbox = is_sandbox
        self._client = None
        self._services = None
        self._target = None

    def connect(self):
        from t_tech.invest import Client
        from t_tech.invest.constants import INVEST_GRPC_API, INVEST_GRPC_API_SANDBOX

        if self.is_sandbox is None:
            try:
                with Client(self.token, target=INVEST_GRPC_API_SANDBOX) as c:
                    accs = c.users.get_accounts()
                    if accs.accounts:
                        self.is_sandbox = True
                        self._target = INVEST_GRPC_API_SANDBOX
            except Exception:
                self.is_sandbox = False
                self._target = INVEST_GRPC_API
        else:
            self._target = INVEST_GRPC_API_SANDBOX if self.is_sandbox else INVEST_GRPC_API

        self._client = Client(self.token, target=self._target)
        return self

    def __enter__(self):
        self.connect()
        self._services = self._client.__enter__()
        return self

    def __exit__(self, *args):
        if self._client:
            self._client.__exit__(*args)

    @property
    def api(self):
        if self._services is None:
            raise RuntimeError("Сначала используйте with BrokerClient(...)")
        return self._services

    def get_accounts(self) -> List[AccountInfo]:
        resp = self.api.users.get_accounts()
        return [
            AccountInfo(
                id=acc.id,
                name=acc.name or "Без имени",
                type=str(acc.type),
                is_sandbox=self.is_sandbox or False,
            )
            for acc in resp.accounts
        ]

    def get_main_account_id(self) -> Optional[str]:
        accounts = self.get_accounts()
        return accounts[0].id if accounts else None
