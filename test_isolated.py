import socket
import struct
import unittest
from evdev import ecodes as k
from isolated import Remote, connect, read_exact


class ProtocolTest(unittest.TestCase):
    def test_packets(self):
        a,b = socket.socketpair()
        with a,b:
            a.settimeout(1)
            b.settimeout(1)
            version = b"RFB 003.008\n"
            b.sendall(version + bytes([1,1]) + bytes(4) + struct.pack(">HH",1920,1080) + bytes(20))
            io = Remote.__new__(Remote)
            io.sock = a
            io.x, io.y = connect(a)
            self.assertEqual(read_exact(b,14),version+b"\x01\x01")
            for key in [k.KEY_W, k.BTN_LEFT]:
                for state in [1,0]:
                    io.write(k.EV_KEY,key,state)
            self.assertEqual(read_exact(b,28),bytes.fromhex(
                "0401000000000077 0400000000000077 050103c0021c 050003c0021c"))
