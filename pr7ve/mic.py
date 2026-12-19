"""The microphone for Fairlight-style recording: Qt's default audio input handing 16-bit bytes to a callback.
Anything with the same `rate`, `channels`, `start(on_data)`, `stop()` can stand in for it (the tests feed a tone)."""
from __future__ import annotations

from PySide6.QtCore import QObject
from PySide6.QtMultimedia import QAudioFormat, QAudioSource, QMediaDevices

from . import recording

SAMPLE_FORMATS = {QAudioFormat.SampleFormat.Int16: "int16", QAudioFormat.SampleFormat.Int32: "int32",
                  QAudioFormat.SampleFormat.Float: "float32", QAudioFormat.SampleFormat.UInt8: "uint8"}


def available() -> bool:
    return not QMediaDevices.defaultAudioInput().isNull()


class MicInput(QObject):
    def __init__(self, parent=None):
        super().__init__(parent)
        device = QMediaDevices.defaultAudioInput()
        if device.isNull():
            raise OSError("There's no microphone or other sound input on this computer.")
        fmt = QAudioFormat()
        fmt.setSampleRate(recording.RATE)
        fmt.setChannelCount(recording.CHANNELS)
        fmt.setSampleFormat(QAudioFormat.SampleFormat.Int16)
        if not device.isFormatSupported(fmt):           # the device's own format, turned into 16-bit as it arrives
            fmt = device.preferredFormat()
        self.kind = SAMPLE_FORMATS.get(fmt.sampleFormat())
        if self.kind is None:
            raise OSError("The sound input offers a sample format PR7-VE can't record.")
        self.rate, self.channels = fmt.sampleRate(), fmt.channelCount()
        self.device = device
        self.source = QAudioSource(device, fmt, self)
        self.io = None
        self.on_data = None

    def name(self) -> str:
        return self.device.description()

    def start(self, on_data):
        self.on_data = on_data
        self.io = self.source.start()
        if self.io is None:
            raise OSError("The sound input couldn't be opened.")
        self.io.readyRead.connect(self._read)

    def _read(self):
        if self.io is not None and self.on_data is not None:
            data = bytes(self.io.readAll().data())
            if data:
                self.on_data(recording.to_int16(data, self.kind))

    def stop(self):
        self._read()                                  # what's waiting goes into the take too
        self.source.stop()
        self.io = None
