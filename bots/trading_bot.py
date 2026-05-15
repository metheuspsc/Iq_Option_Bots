import threading
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime
from queue import Queue
from typing import Optional

from dateutil import tz

from exchanges.exchange import Exchange


class BotStopped(Exception):
    pass


@dataclass
class TradingBot(ABC):
    exchange: Exchange
    pair: str
    entry_value: float
    stop_gain: float
    stop_loss: float
    loss: float = 0.0
    gain: float = 0.0
    lucro: float = 0.0
    poll_interval: float = 1.0
    _stop_event: threading.Event = field(default_factory=threading.Event, init=False, repr=False)
    _messages: Queue = field(default_factory=Queue, init=False, repr=False)
    _chart_df: Optional[object] = field(default=None, init=False, repr=False)

    @abstractmethod
    def sinal(self, df):
        pass

    def stop(self):
        self._stop_event.set()

    def is_stopped(self) -> bool:
        return self._stop_event.is_set()

    def log(self, msg: str, level: str = "info"):
        self._messages.put((level, msg))

    def drain_messages(self):
        items = []
        while not self._messages.empty():
            items.append(self._messages.get_nowait())
        return items

    def _check_stop_conditions(self):
        if self.lucro <= -abs(self.stop_loss):
            raise BotStopped("Stop Loss batido!")
        if self.lucro >= abs(self.stop_gain):
            raise BotStopped("Stop Gain batido!")

    def get_profit(self, valor):
        valor = valor if valor > 0 else -abs(self.entry_value)
        self.lucro += round(valor, 2)
        self.log(f"WIN: {round(valor, 2)}" if valor > 0 else f"LOSS: {round(valor, 2)}")
        self.log(f"Lucro Líquido: {round(self.lucro, 2)}")
        self._check_stop_conditions()

    def wait_complete(self, order_id):
        while not self.is_stopped():
            order_status, valor = self.exchange.api.check_win_digital_v2(order_id)
            if order_status:
                return self.get_profit(valor)
            time.sleep(self.poll_interval)
        raise BotStopped("Bot detenido por el usuario.")

    def run(self):
        try:
            self.log(
                f"Iniciando sessão. Par: {self.pair} | Stop Loss: {self.stop_loss} | Stop Gain: {self.stop_gain}"
            )

            while not self.is_stopped():
                df = self.exchange.candles_to_df(pair=self.pair)
                self._chart_df = df

                last_dt = timestamp_converter(df["from"].iloc[-1])
                server_dt = timestamp_converter(self.exchange.api.get_server_timestamp())
                self.log(f"Último candle: {last_dt}, Servidor: {server_dt}")

                entry_sign = self.sinal(df)
                status, order_id = self.exchange.api.buy_digital_spot(
                    self.pair, self.entry_value, entry_sign, 5
                )

                if status:
                    self.log(f"Entrada: {entry_sign}, Valor: {self.entry_value}")
                    self.wait_complete(order_id)
                else:
                    self.log("Error al realizar la orden.", level="error")
                    time.sleep(self.poll_interval)

        except BotStopped as e:
            self.log(str(e), level="warning")
        except Exception as e:
            self.log(f"Error inesperado: {e}", level="error")
        finally:
            self.log("Bot finalizado.", level="warning")
            self._stop_event.set()


def timestamp_converter(x):
    hora = datetime.utcfromtimestamp(x).replace(tzinfo=tz.gettz("GMT"))
    return hora
