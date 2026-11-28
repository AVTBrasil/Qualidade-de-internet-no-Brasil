from scapy.all import IP, ICMP, sr1
import logging
import argparse
import re
import subprocess

logging.getLogger("scapy.runtime").setLevel(logging.ERROR)

parser = argparse.ArgumentParser(description="Ping and IP address range.")
parser.add_argument("interface", type=str, help="Interface Name")

args = parser.parse_args()

interface = args.interface


def get_ip_address(interface):
    result = subprocess.run(
        ["ip", "address", "show", interface],
        capture_output=True, text=True
    )
    ip_regex = r"inet\s+(\d+\.\d+\.\d+)\.\d+"

    match = re.search(ip_regex, result.stdout)

    if match:
        return match.group(1)
    else:
        return None


first_octets = get_ip_address(interface)


def ping_scan(octets):
    if octets:
        for last_octet in range(1, 255):
            ip_addr = f"{octets}.{last_octet}"
            packet = IP(dst=ip_addr) / ICMP()

            response = sr1(packet, timeout=1, verbose=0)

            if response:
                print(f"{ip_addr} is up")
            else:
                print(f"{ip_addr} is down")
    else:
        print("Could not take the specified IP")


ping_scan(first_octets)

def main():
    parser = argparse.ArgumentParser(description  ='Ping an IP adress range.')
    parser.add_argument('interface', type = str, help = 'Interface name')

    args = parser.parse_args()

    interface = args.interface()


if __name__ == '__main__':
    main()