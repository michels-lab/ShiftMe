"""Golden exact bytes from c8906ef prior procedural kernel, all six phases."""
import unittest
from hashlib import sha256
from shiftme.art import scene

REFERENCE = {
    'midnight:1x1': '89077c6728d48b710349c9e0a538c46c0952507b61da2d7aae1721c6dbd4db00',
    'midnight:2x3': '2ada40acc50eee2e0d0f21b74f844bb9a7750d6ae034584122a8a73634f2dc3f',
    'midnight:31x17': '667bca16401a8bafc6722c9a3eabadf7128f70172d600059f4bb0cd086569618',
    'midnight:641x359': '01ca30827dbe45241982e692f624fb45b109393ff68aeaa0074c62bd6557a817',
    'midnight:960x540': 'ceae4b37622a88c3fe8aa2bd64159da5a4fdd13400bc0e6a4e056ccd97749898',
    'midnight:1350x760': '0e97ef3cb5db2a51ab04d4de6a1aab0104393f9b112c90ce66e7c7daf03610b9',
    'noon:1x1': 'e158355aaf44b56463c6b3684ee83bbacd3db098666d78f939b895fc80229a68',
    'noon:2x3': '7cd60492de21b5654be55850afe885c79c1019ed8ad622bcdb2802038647c90b',
    'noon:31x17': '6d619f54a1f9c37d1b3f1df351b88c09cf97623a987b1279a5843bd4eccf7ea0',
    'noon:641x359': '8e37ff79562e16d31a8515ad256af9096af1b33b0691fe61f44b230c4b76e92f',
    'noon:960x540': 'd1d078185e6e8128c0fdb98416054d701a596e1ceb040083ab1c3f005e5aefef',
    'noon:1350x760': '78561d1acd6ff90e770ef7ac513f7c9c44ca20e2e5d22c65571056eabb131213',
    'dawn:1x1': 'f9dc314a0bce826a49c1e9ea4fde37b2a5a42402cfe0e550eb9e2ecbb005c726',
    'dawn:2x3': '39f47d0f9dfb9daaeadbbb22021903a277bbb414a7bf2c3f6a302430bfd33965',
    'dawn:31x17': 'c4fd0bad9e003d8520fb4e52b816baf249fe607a5e1b1eb966957c1929820bc5',
    'dawn:641x359': '82ae4e3e9f48b5b074fc758259a6aea86a70fc5c1678563bcc4e4358c7e11524',
    'dawn:960x540': '01be3877d2cc58d0295ce5718154bd80e4d8d70f298359684d2560bf5205cf60',
    'dawn:1350x760': 'f55f096ac11108ec137fd61201bb1907f80178ce0159a1721ca03d86a2d272ae',
    'day:1x1': '239bd81976a6aa4703264053c051b01e1b9d2482e8816b61678f072c9942bffa',
    'day:2x3': 'ab2ff7c7e755f5c1dc4e1804ecc6eb25e1765e7b20028db32f541488f4967bc9',
    'day:31x17': 'b9c2e509eb40db254513114e4dfc73bb017a957accb8fc3c8690d89092bd6fdf',
    'day:641x359': '416673158fa87e5ac5d818638a9332f2113290926f25eb1bdf1212fc71de8792',
    'day:960x540': '099b8506c1de359e35a65b5756161fdad5c2a58e7e878a0f2e72c23cf5f30776',
    'day:1350x760': '1fce2c16ea04176eb2eed0354de95009fcd99a092b33e11351c19272e2e734ae',
    'dusk:1x1': 'e38f4d0be3d5047a38e7fab9d03ad103cb3b3783da84908bd938d54c87d673b2',
    'dusk:2x3': 'afdf60d45f49b25ccc19a2410a8e8bf485d1c898dcefd2a34cf65875e1ffb14d',
    'dusk:31x17': '6746e9b0a2938866e40843cae3ae43d0a0e284b8ecbc1e0b2088e7c1c0c2bc12',
    'dusk:641x359': '5437ccac3af77acfd181d4324aa68ab20fb092a97ea84518e43c008b1c4c1382',
    'dusk:960x540': 'f5d841b0a0d7883c055cb8f6f329c0202501649e025812b4e9bc5d48396e56bb',
    'dusk:1350x760': 'e8f16c1cd73ef38459461dbaca5913bf075923d16393107cecf502d30af697c0',
    'night:1x1': 'ec694c4486ca652a6b36ab60d1a0f05102460a5d48daeebd1c17cb6ed5c374c3',
    'night:2x3': '9e05a2b11dc920a37f307ec04a04a1aae11a2c18eecde68211424e2ba67ab70e',
    'night:31x17': 'a48e395ce049ce09cf40becb2ab28cf0322ced3ceab3976955faea6024cc105a',
    'night:641x359': 'ecfb32599047cef5113e67382600ecf20a2abd2cb6f3ac768881ee7aa63d9d84',
    'night:960x540': 'cc34d458f64fe75d466c45cba29a4a487f57a0d975510d901a96cf91f2c9c5f9',
    'night:1350x760': 'aba06cf760a2642f1406dca040c0abec594d5515a046269775c55f97c2eb9d12',
}

class SceneParity(unittest.TestCase):
    def test_all_six_phases_and_odd_even_sizes_preserve_exact_bmp(self):
        for case,expected in REFERENCE.items():
            phase,size=case.split(":")
            w,h=map(int,size.split("x"))
            with self.subTest(phase=phase,size=size):
                self.assertEqual(sha256(scene(phase,w,h)).hexdigest(),expected)
