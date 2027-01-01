#!/usr/bin/env bash
set -u
set -o pipefail
python3 - <<'P59PAYLOAD'
import base64
import gzip
import hashlib
import os
import sys

T = 'tests/test_task_registry_omnia_merge.py'
D = 'docs/OMNIA_LEGACY_MERGE_PLAN_20261229.md'
T_SHA = '3ced773e4d7268069e622ccd6f4644004ba6ffae0e82d5970899b1bfd48ac977'
D_OLD_SHA = '9f24dab48fb3fc167918a001c7dce44a3c4111eaed172e5c17cb331656ade9b5'
D_SHA = '4a500d059ed4b5f9440e6d6455ee59c53bfe7c4efb58f64ad0b01df0497bafca'
PAYLOADS = {'docs/OMNIA_LEGACY_MERGE_PLAN_20261229.md': {'chunks': [('H4sIAAAAAAACA41YTXPbOBK941d0TQ4r14h25MTftQcnVmZUcSSvLc9u7YWCSFjCmCI4AKlEU/nx+xogKUp2UntIhQIa3Y3u190PfkOTL+PRNd2qhUw29EXZhaK7TObUu1tKp+ji/ReKKHy/OxDiRpbqko7fHp9Gg+Po+OKQHnJZuKUpSebJ0thLsqow5EoI',
                                                          '5025635701941aaf5fff0851e8f033859c4f2af6cc2294f73b41cd2105bc613a'),
                                                         ('0myePJ2fnb6bid7MrHIto/Xbw9Po4v0qyrzFKNWuME6X2uSzgz59GH6a3A/pr0pVCjpUQW9PTv/hyHzN6Ulnyh0KMVzrVOWJojmcuqRZaUzmjkrlyljna5WXxm4Oi82MZEm1feoN3p0HBXSEO50KFufvwYBWJnl2V/SntGvtar/onzTYHhicvaX2gJc/oCKr',
                                                          '539e2598b00793f34309b3d971b5e6070b67c2860be9d408d1f62ab9ce2fd8b9'),
                                                         ('nEi1VUlJK1UuTYqja5Xh+jLV+YLME81NuYR4WmWKSqvgPY2xxLtzlZmvpJ2AWr1CrNIrwnG7CdtfpfOK6MmaFZVLRYlJFS7/5g1d340o1WtOFUehN/nwMLz/Y3jTr/0g7wdy9SBXOJdJ5yjHp+u3x0qoy0srkxIuDb/JVQEPI8Jv5AGGF9qVdnMp6mDMQmwO',
                                                          'a3a10a804409c1cb277b593351af8abd298ba375b5dc2200ce854ce3e12143ac'),
                                                         ('S1u58jBIxY1UvB4cXvul+3plhnvRw79udamiuUyeVSp6hbIOm95jmVgDn3QOkOC3Q96t1A6hTlWqEw4GKWuNdYDNTVVkfi3YGPL6DHmYhd+I5ydT5el2fZSvZabTsD21Mm/RJdQ3YA1mZhlcicM9nD9UFSlMxAigxIf0awtVxksIAk6zPtANp/InY+EwSVG2',
                                                          'c02712b424818a7aef82ee5cae2db7bcdfc5366b7264ddb9f76ec969b284f2e8'),
                                                         ('imuor2SCzCEdpbIrncssrDtKZJ6jOiwSLW15RWuTyHmVSbsR48k0fphe30+HNzB4/zgej8a/4evh8ePH4fBmeHNwSL5sRKieOFXrWOUL2Am5iBNjFSdgLyevJEToPFqpFS7TRnv2h8wqtY3cZ7UJP/rURipoVLaOFuQE1mA2jbchaMPVCtGsiRx/zzdxKd3z',
                                                          'fbf12ae2d6b9f72fed8626306bf1f08148c58423135426ff2fc45446fee62998'),
                                                         ('jL5qFMReAIb/GX58DBG4ux/eXd/7z9E4/nQ7+u33Kb4/Tr7c3Q6DyKfr0S1DfScd40k3H7biPkHTpbIKAop+KYxFe/Il/AuKBJJIR4Q7IimOy40LjHfFaDwdjqckF5LR6dd95Nt6QZXkXKdYKDZ8VJehKj9UAHpJ1xAIJ9RflQYSudjUNwQDLcb7wXai+Sbi',
                                                          'e757e0655a0fcb1880782c1459802369cc318fffd0539378a6af2e955a42b5ee'),
                                                         ('/6l30jaZ87rHoHC/U114vEff697zvVYMGCHW+MkAq7AuvkdRxP8umw8shUOhLb5SscUGCganrLwLpKN9IHm5u9HtZOq9R2XqnHsy9c5rd2nPGGf6FVPvX5jaEawNTXwteBMXaNrvf2BDcg+LeQyUuty8Yu3k5cV2jgSxQuW+Ve9pR8vUq7rOtirPXqjsyv1U',
                                                          '68a2affaa1045868e800ed62e554843772b20086ea50b3fce8e7063f249dff1b'),
                                                         ('oTMVcPqKm+cvdO6J7qsVYUKj/BQmrXRJvVPjxem/VZ8M2pBHDppuZ5T2u6gSn4d3Uw50kUm05ApRyYBlFzCaGEDcefivZFH4rJeM5F5nXvtCuxR5PdFSlSnGR1DFR70qjILCQl1+sFMnH1An48nLUtlgD8N6O6u3VfFZFahi19zC+4isXnlbGAHKZr4iw7BC',
                                                          'c782e226b072fd9621be1fbe4bbe8f85e212d76440ea1a108e4178733bbfe4a0'),
                                                         ('3y3kXGdINq0QYUzcGsGiZ7h8c5doU7lsQ6k1/o6+O6maXRw0XISDEgoQnRzdA/G/FCJA3aeuBqFLlmoF93qDUwy0mo6UKsu0n9PxU+U4aL3BAJPIbzemaghR76I5WOU8qJ3M4tBrofW8ObWqslLHYBUqaw+eNwe3KhHPSqIDA1TxABL9hrnUahKzyJHGtYrR',
                                                          '02056ed7d33b4ca80e424afde7d6ba3c30648dce6e8039224b4122de6e2aee40'),
                                                         ('Q5dYsSzdUbXjvDUVhgD1zlrfv6mk8q2i8aG9ta80ePyuWSgMJjhGAPM0vxxU1POxd9zI8cDYd2dQw+YxZxGVNtkPrAqnTwNU+tQABcDyUORg40PPgRLcZEMGZSREQEdoB+7IMlpXXL39Gjeoat396QPtjhbQ8VVyPfYbFQ4RsMj8Ubhf95AHxtGryehq2BPb',
                                                          '8bad34c8687d536d691eaf2e497f9f50da5e0c95d584b452c5e96ab3bec51517'),
                                                         ('7Q/MFf2VMD6UTfzEBtJXV9vrYapLcqqQfMN+C91o4SlUqnCIxTBlMTSeVU48EkM873TmSQmji3oN0z4IwP7B2AgcxFcA96WI6hFw2TBGGfiQUqkT9fyHtw2Bg9SfYMvwrLclHgdXyJ/KUmyWVnOgrqimC5xYgO5KeD5HnQkf2JqrmdevVNvCV0PgrtCwwrEw',
                                                          '08358dd57bd121d1c943ffae47b68bd71693a88096f5e3cf8f2104d80c65ab3a'),
                                                         ('JEVrW3ruC2erQHavxzcd1VdoJM85vzZaLhzOiV7DjgDWJbg8uco+SWavzKD5irqkhSxapgDuGlCNrgCQJTE2XSyBcFWLx2idsdPc92YHl3UvbKIdmha833SZG7colCLt8dXtBrOcwD+jTsAWlUSaI1HoPEcMnAF/4mnhW+5cLeVac09cyhzD5Ulq1GlmqjTb',
                                                          '1294ac001cf167091ff0e3b9fd762f0a1bb84c4ab5593ea474693b7d26ac511e'),
                                                         ('/AQsF7tg2R37L6DSjPIO8fJ9O5Sz4NNRe/V62DQsbPZz3jDbxZ9gaqi5t4GDo5Ukz4WBQvohIH1XfolI0UHkUqOJoC9tiF8OgTGiJS6WQMGc/QG5wzNLL/IVO97Bk+h40GTrqHVlF6Rbf1oYRqxcdPxsUAgvPQV+DXmB/O7jafcJgAc95cZfx6cO7cwXU6i5',
                                                          '1dbf1411a4ff852b2ed6adbb7f13960cc7b959a140e50ab6234b04910cc6d2b3'),
                                                         ('Pu/VGOPdIzP3HqxVvdoXfDi04vvhx+EI78+ju9vr8Rj/Xz9Of5/cj/6Lz8fx5/Hk3+PdN5LXHt6HovMuDKQeW02cqNwUinyEfGb9tZziu+IJZlWNSC5qJ9CLbRfNbMTThQ65aFhSXZEOPIq4gYY+Tp7PHYppC8vQfj2VYtfql7zFcRCnKg/1koYaQQ8IDQb0',
                                                          '7d16d7ab121c565f3a65b0fb163f50233dbdbb1758e9f51e9c302122784c2577'),
                                                         ('qIyYIZemlJkTYvDuYktnTt7T3p8eQCsyPBa1n4VcEsiSS6wG2Wn/nEHc0UX73lHfkGVMNBAvd/C6+Yut+ZO3W/MXZz8xH2DD5e0V/D/WgxUfHRAWjcLhspbllv/56Gl+7fNamyb/B4mCqadnXW17YE1/K2te+CbE/bFvh84P8kPxP9O37/y7EgAA',
                                                          '58c3edbadcc79c1a651d2021b8fe162a7c938ee221d48a688f032c6950c5896c')],
                                              'sha256': '4a500d059ed4b5f9440e6d6455ee59c53bfe7c4efb58f64ad0b01df0497bafca'},
 'tests/test_task_registry_omnia_merge.py': {'chunks': [('H4sIAAAAAAACA71YbW/bNhD+rl9B8JOd2a6ToQMWwB+M1GuDpHZqO+uwICAY6WxzsSmVpNx5w/77jtS74vglCSoUTiXx3p577ngUpfRLDDEQbSAi3fe/nhPD9SNRMBfaqA1Zwpz7GyKkAWlIFCoDATEhMQsg4UoKTvo3lx3Pm+J9unby5VoYKFQITSIFGtQa',
                                                         '21427ab1dd70647262e52d2c7575a1f3e10e44720d17130624eae13cc1d49c74'),
                                                        ('RWPpL7icQ9AhKKKBGNBG4+I2/G1XaU/gbWqOz7mQ2jhjQrZXsApRX2J2im6OMxNcBiQSkmhYcWmET+Y8Qk0oCzwg4YxosUSFyw3xl1yshJwT+BaLNbdPyQMs+FqEquNRSr2ZCleEsVlsYgWMEbGyUaMJGRpuRCi156XPYimM9d9LhJxjLIA1AzkXEjpGxdow',
                                                         '850d9a2c7ff5d8e39047b5f37f6efe0a8444afb9164f0f0489183caf06296cc2'),
                                                        ('P0Q969OOBZYVqCQqGh7Bq399Pfo6+MCm/ckVm0z708Gk5V6Uo2x5zYPsoFdrUJovWcANZ6swgGVmzurDZE1Ij9Cz7tkv7dOz9s/dabd77v795H4pLmDDwR/TLatOS6s8L4AZYTauhgtOBD1q/9Pudk9pi5ycPH7naq6b5y4WRDsGjToD4ZskbntlkunfVv4i',
                                                         '11ec2030b97475e96b278ffc195a2d8ed24e69e74767a132ca9ee3dc77e12f37'),
                                                        ('fPgLfIOx9OgUQS7uabHGV8CRkYyb3jSFrFky1okjxAAaqR/ujQJMrHRINE5OknVNjAWZoXUF8JHF+TOoOVj7upGlu2NvL7iGNDCLggZzGzU0LGfpQ3vZ206e8V5FeQNtZsJWacYMRzGmAQLNBBoUmEd/Af5jFGJV1C24Yu1VDXUSUJK8JL/NZtUnjBSUGXyL',
                                                         '56c336047e786ea31a7cf98bf7ceaa05c28605403ab3bc35bc48ee23d02091de'),
                                                        ('+dJlrqOR2rFuEXoxHiD7PtBCYIFKQ+d+zUrulG4UWd9hCGutkSprtsjpjpXpqrvu/S7HdolFKpzbbsKwaAGlXWEVKqrIB3G0FH4GGSbC8gyCndncDfJ3YRZl/8ZcaNCN3y3ZBkqFqqT2QNV1shglAMnLEjrrlD6gsBhmApaBPtb9FRhuG0bvXxop7IbCbOg5',
                                                         '29b3bed835457e4af8d0f0d7658c4aee88f299e0e65c49759ace0a45d2a59b8f'),
                                                        ('oQsxX9D/SrFtpdwcTKLlICY4yuXlbNNTre99opmrd4Wn963U1TpSS3QQ+z1bY8vU8YOVPxqaJCgVhobWK2mrVCW3dVxaJOIKtx1WbZmJ9lzylWbOXmamjHRF+53DPVVFZqFKaOC23LJ7OcJla/etqq4yFoXDpVX1HNomAEjrJfKb4dbOhGY4LmDRCrM1l0kc',
                                                         'fde2de5f3412f2dfb4c8ed4ec75cb2ece2e608556d890dc6ea77f6e8faedd56e'),
                                                        ('v/GlhsaCa26MalQcRcOWGA4cfVhSn/D7eCGblaSh9ejF6PPN9cC1o0OTsKfkzmgza5cVsZKp5yHOSqq017Bk82Q4XLG8Ni38L4Y8VWj9PQa+0tJEQ/Ck/yjA6Scob5RVCArGVZ/7Ubv+LJ196hh+Glxc3Ywuh1UY7VXZa3r09uZD/+kiroyYcd927lmPopPm',
                                                         '3796315c4eab1a62ca8c68386f110f861323154ad91c21a0660ac73aac845bdd'),
                                                        ('/N27zKt2zY0dhEgBeGH3zKSLBopDjynnnBvbSlMMDtBUEsXI0JmtodXZhhuXwKFNazGXK9ekFJda2NHnFbvuc+RI7DA+hx28INS9T29SAI7JSD6p9CeTy4/D3aNKJpS4ZgdYa9yOv2U/jspkoaqawiryQibYJ9662i6w31bcbz3KZP1vOJqyfnLWeWEveGkH',
                                                         'd1058cf57b0bb27e84fbce6195949ff4dc817604752ce1adb1842660edf8406a'),
                                                        ('cFXvh6toCQaKXLfKjXJL4rHEDVevaz7OdKqoYvlyyG7Go4/jwWRCDyFd7kxBu7KKetZj+SjD7zLLunC9iuWncvawyQ+mz5wwqsm7HV4NR1+H9OBjxVOBt+OV/akHzGOzwMHwHwhqMWcvkmMWtu5wtmM7G4bmUjZo/3b6aTS+/NN29W1n9eZutErizf2bphW1',
                                                         'd8c96c25da4e30602e418c57f8c5b932602baa4e6aa22a96a4c186b9facc1045'),
                                                        ('XeCpo7T5o+ArdXVY28aUHq1e0Zx/8H5droad2/XX0dilcVyfj978/FsdghMEqgdVN1gnL+xonVp+Mj5XDrNIlUoI963jh/vUl4SvBzpRsl/GescUH4HS9ogqfThoiD+UV34og6cfV/YUyhVstpeJ1bb9OFsbmAXut3iu3PnJ4Fjj2+f71FQ7mZvfRPme+nMl',
                                                         '6a0d78a8ddd78706a08c6eaee35666ee32c4720c11dc7d9c42d06fd6ad4ebe0b'),
                                                        ('VDHbympv36ZVJd5rfKwUWA2D7UNNfojZQ6+9X822nKzzzyN3FEvVzYvS/iZzN70/6Exd+XrRIntVPQPfdBPB2+S4NpqkQB6aZc8TM8KY5Cv7obzXI5SxFReSMZo4ln8xtU8ba1APIU6am95Z0/sfw7ELgXoYAAA=',
                                                         '5be3df6818a26c8a3a549c508052cbe3755690396449f23a68fcbce9370734af')],
                                             'sha256': '3ced773e4d7268069e622ccd6f4644004ba6ffae0e82d5970899b1bfd48ac977'}}

def sha(data):
    return hashlib.sha256(data).hexdigest()

def file_sha(path):
    with open(path, 'rb') as fh:
        return sha(fh.read())

def fail(message):
    print(message)
    sys.exit(1)

created = []
replaced = []
old_d = None

def rollback():
    for path in created:
        if os.path.exists(path):
            os.remove(path)
    if D in replaced and old_d is not None:
        with open(D, 'wb') as fh:
            fh.write(old_d)
    if T in replaced and os.path.exists(T):
        os.remove(T)

try:
    if os.path.exists(T + '.new') or os.path.exists(D + '.new'):
        fail('059_PARTIAL_STATE_FAIL_STOP')
    t_new = os.path.isfile(T) and file_sha(T) == T_SHA
    d_new = os.path.isfile(D) and file_sha(D) == D_SHA
    if t_new and d_new:
        print('059_PAYLOAD_ALREADY_PRESENT')
        sys.exit(10)
    if (os.path.exists(T) or not os.path.isfile(D)
            or file_sha(D) != D_OLD_SHA):
        fail('059_PARTIAL_STATE_FAIL_STOP')
    with open(D, 'rb') as fh:
        old_d = fh.read()
    decoded = {}
    for path, spec in PAYLOADS.items():
        compressed = bytearray()
        for chunk, expected in spec['chunks']:
            if sha(chunk.encode('ascii')) != expected:
                fail('059_CHUNK_SHA_FAIL')
            try:
                compressed.extend(base64.b64decode(chunk, validate=True))
            except Exception:
                fail('059_CHUNK_DECODE_FAIL')
        raw = gzip.decompress(bytes(compressed))
        if sha(raw) != spec['sha256']:
            fail('059_FINAL_SHA_FAIL')
        decoded[path] = raw
    for path, raw in decoded.items():
        with open(path + '.new', 'wb') as fh:
            fh.write(raw)
        created.append(path + '.new')
    for path, spec in PAYLOADS.items():
        if file_sha(path + '.new') != spec['sha256']:
            fail('059_NEW_SHA_FAIL')
    os.replace(T + '.new', T)
    replaced.append(T)
    os.replace(D + '.new', D)
    replaced.append(D)
    for path, spec in PAYLOADS.items():
        if file_sha(path) != spec['sha256']:
            fail('059_TARGET_SHA_FAIL')
except SystemExit:
    rollback()
    raise
except Exception as exc:
    rollback()
    print('059_PAYLOAD_FAIL:%s' % exc)
    sys.exit(1)
P59PAYLOAD
rc=$?
if [ "$rc" -ne 0 ] && [ "$rc" -ne 10 ]; then
  exit "$rc"
fi
verify() {
  python3 tools/test_inventory.py | python3 -c '
import json, sys
d = json.load(sys.stdin)
t = d["totals"]
entries = [e for e in d["entries"] if e["path"] == "tests/test_task_registry_omnia_merge.py"]
ok = (t["files"] == 150 and t["tests"] == 997 and t["mock_call_sites"] == 11
      and len(entries) == 1 and entries[0]["namespace"] == "current"
      and entries[0]["tests"] == 14 and entries[0]["mock_call_sites"] == 0)
if not ok:
    print("059_INVARIANT_FAIL")
    sys.exit(1)
print("059_INVARIANT_OK: 150/997/11")
' || return 1
  python3 -m unittest discover -s tests -p 'test_task_registry_omnia_merge.py' -v || return 1
}
verify || { echo '059_VERIFY_FAIL'; exit 1; }
echo '059_TESTS_OK'
if [ "$rc" -eq 10 ]; then
  echo '059_ALREADY_PRESENT'
else
  echo '059_APPLIED'
fi
