#!/usr/bin/env python3
"""Uninterrupted Moto DynamoDB API baseline; no controller behavior implied."""
import argparse
import fcntl
import json
import os
from pathlib import Path
import socket
import struct
import subprocess
import sys

from kms_experiment import save, wait


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--tools', type=Path, required=True)
    parser.add_argument('--record', type=Path, required=True)
    parser.add_argument('--parent-namespace')
    args = parser.parse_args()
    if not args.parent_namespace:
        return subprocess.run(['unshare','--user','--map-root-user','--net',sys.executable,str(Path(__file__).resolve()),*sys.argv[1:],'--parent-namespace',os.readlink('/proc/self/ns/net')], env={k:v for k,v in os.environ.items() if k in ('PATH','LANG','LC_ALL')}).returncode
    import boto3
    from botocore.config import Config
    args.record.mkdir(exist_ok=False)
    require_namespace = os.readlink('/proc/self/ns/net') != args.parent_namespace
    interfaces = [line.split(':')[0].strip() for line in Path('/proc/net/dev').read_text().splitlines() if ':' in line]
    routes = Path('/proc/net/route').read_text()
    save(args.record/'isolation.json',{'namespace':os.readlink('/proc/self/ns/net'),'parent_namespace':args.parent_namespace,'interfaces':interfaces,'routes':routes})
    if not require_namespace or interfaces != ['lo'] or [line for line in routes.splitlines() if line.strip() and not line.startswith('Iface')]:
        raise RuntimeError('isolated loopback namespace required')
    with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as s:
        flags=struct.unpack('16sH',fcntl.ioctl(s.fileno(),0x8913,struct.pack('16sH',b'lo',0))[:18])[1]
        fcntl.ioctl(s.fileno(),0x8914,struct.pack('16sH',b'lo',flags|1))
    result={'scope':__doc__,'passed':False,'isolation':{'interfaces':interfaces,'routes':routes}}
    with (args.record/'moto.log').open('wb') as log:
        process=subprocess.Popen([str(args.tools.resolve()/'moto-venv/bin/moto_server'),'-H','127.0.0.1','-p','8000'],stdout=log,stderr=subprocess.STDOUT)
        try:
            client=boto3.client('dynamodb',endpoint_url='http://127.0.0.1:8000',region_name='us-east-1',aws_access_key_id='fixture',aws_secret_access_key='fixture',config=Config(connect_timeout=1,read_timeout=3,retries={'total_max_attempts':1}))
            wait(lambda:client.list_tables()['TableNames']==[],30,'empty Moto inventory')
            create=client.create_table(TableName='ack-emulator',AttributeDefinitions=[{'AttributeName':'pk','AttributeType':'S'}],KeySchema=[{'AttributeName':'pk','KeyType':'HASH'}],BillingMode='PAY_PER_REQUEST')
            save(args.record/'create.json',create)
            describe=client.describe_table(TableName='ack-emulator')
            inventory=client.list_tables()
            save(args.record/'describe.json',describe);save(args.record/'inventory.json',inventory)
            if inventory['TableNames']!=['ack-emulator'] or describe['Table']['KeySchema']!=[{'AttributeName':'pk','KeyType':'HASH'}]:
                raise RuntimeError('independent describe/inventory mismatch')
            client.delete_table(TableName='ack-emulator')
            cleanup=client.list_tables();save(args.record/'external-cleanup.json',cleanup)
            if cleanup['TableNames']:raise RuntimeError('table cleanup incomplete')
            result['passed']=True
        except BaseException as error:
            result['error']=str(error)
            raise
        finally:
            process.terminate()
            try:process.wait(timeout=10)
            except subprocess.TimeoutExpired:process.kill();process.wait(timeout=10)
            with socket.socket() as s:
                s.settimeout(.2);closed=s.connect_ex(('127.0.0.1',8000))!=0
            result.update(process_returncode=process.returncode,listener_closed=closed)
            if not closed:result['passed']=False
            save(args.record/'result.json',result)
    print(json.dumps(result,indent=2))
    return 0 if result['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
