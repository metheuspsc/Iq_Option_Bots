import time
from typing import Optional

import pandas as pd
from iqoptionapi.stable_api import IQ_Option

from exchanges.exchange import Exchange


class IQOptionExchange(Exchange):
    @property
    def api(self) -> IQ_Option:
        cached: Optional[IQ_Option] = getattr(self, "_api", None)
        if cached is None:
            client = IQ_Option(self.username, self.password)
            ok, reason = client.connect()
            if not ok:
                raise ConnectionError(f"IQ Option login failed: {reason}")
            client.change_balance(self.account_type)
            self._api = client
            cached = client
        return cached

    def ensure_connected(self, max_attempts: int = 5, delay: float = 3.0) -> bool:
        for _ in range(max_attempts):
            if self.api.check_connect():
                return True
            self.api.connect()
            time.sleep(delay)
        return False

    @property
    def balance(self) -> float:
        return self.api.get_balance()

    def candles_to_df(self, pair) -> pd.DataFrame:
        timestamp = self.api.get_server_timestamp()
        velas = []

        for _ in range(5):
            x = self.api.get_candles(pair, 300, 1000, timestamp)
            timestamp = int(x[0]["from"]) - 1
            velas += x

        dataframe = pd.DataFrame(velas)
        dataframe.sort_values(by=["from"], inplace=True, ascending=True)
        dataframe.drop(dataframe.tail(1).index, inplace=True)
        return dataframe[["from", "close", "min", "max", "volume"]]
