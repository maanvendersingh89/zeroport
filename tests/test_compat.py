import socket
import unittest
import core


class PortTests(unittest.TestCase):
    def test_occupied_port_is_skipped(self):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.bind(('127.0.0.1', 8081))
            port = core.next_free_port({}, [])
            self.assertNotEqual(port, 8081)

    def test_configured_ports_are_skipped(self):
        port = core.next_free_port({8081: '/tmp/site'},
                                   [{'service': 'http://127.0.0.1:8082'}])
        self.assertGreaterEqual(port, 8083)


if __name__ == '__main__':
    unittest.main()
