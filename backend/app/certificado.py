"""Gera o certificado HTTPS do painel para a rede do laboratório (autoassinado).

Uso: python -m app.certificado PASTA [NOME_OU_IP ...]
Cria PASTA/painel.crt e PASTA/painel.key (a chave só é legível por quem roda o robô no Windows, pela pasta do usuário).
O certificado vale para localhost, 127.0.0.1, o nome deste computador e os nomes ou IPs extras passados.
Não sobrescreve um par que já exista: para trocar, apague os dois arquivos e rode de novo.
"""
from __future__ import annotations

import ipaddress
import socket
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID

VALIDADE_DIAS = 825  # limite aceito pelos navegadores para certificados de servidor


def _nomes_alternativos(extras: list[str]) -> list[x509.GeneralName]:
    nomes: list[str] = ["localhost", socket.gethostname()]
    ips: set[str] = {"127.0.0.1"}
    try:
        ips.update(i[4][0] for i in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET))
    except OSError:
        pass
    for e in extras:
        try:
            ips.add(str(ipaddress.ip_address(e)))
        except ValueError:
            nomes.append(e)
    vistos: set[str] = set()
    saida: list[x509.GeneralName] = []
    for n in nomes:
        if n and n.lower() not in vistos:
            vistos.add(n.lower())
            saida.append(x509.DNSName(n))
    saida += [x509.IPAddress(ipaddress.ip_address(i)) for i in sorted(ips)]
    return saida


def gerar(pasta: Path, extras: list[str] | None = None) -> tuple[Path, Path, bool]:
    """Devolve (certificado, chave, criado_agora)."""
    pasta.mkdir(parents=True, exist_ok=True)
    crt, key = pasta / "painel.crt", pasta / "painel.key"
    if crt.is_file() and key.is_file():
        return crt, key, False
    chave = ec.generate_private_key(ec.SECP256R1())
    nome = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, f"Robo IHQ ({socket.gethostname()})"),
                      x509.NameAttribute(NameOID.ORGANIZATION_NAME, "Lapp")])
    agora = datetime.now(timezone.utc)
    cert = (x509.CertificateBuilder()
            .subject_name(nome).issuer_name(nome).public_key(chave.public_key())
            .serial_number(x509.random_serial_number())
            .not_valid_before(agora - timedelta(minutes=5)).not_valid_after(agora + timedelta(days=VALIDADE_DIAS))
            .add_extension(x509.SubjectAlternativeName(_nomes_alternativos(extras or [])), critical=False)
            .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
            .add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]), critical=False)
            .sign(chave, hashes.SHA256()))
    key.write_bytes(chave.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                        serialization.NoEncryption()))
    crt.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    return crt, key, True


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    c, k, novo = gerar(Path(sys.argv[1]), sys.argv[2:])
    print(f"{'Certificado criado' if novo else 'Certificado já existia'}: {c}")
