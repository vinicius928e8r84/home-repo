set -e
export DEBIAN_FRONTEND=noninteractive
apt-get update -qq
apt-get install -y -qq openssh-server sudo python3 git curl ca-certificates >/dev/null
id factory >/dev/null 2>&1 || useradd -m -s /bin/bash factory
echo 'factory ALL=(ALL) NOPASSWD:ALL' > /etc/sudoers.d/factory
install -d -m 700 -o factory -g factory /home/factory/.ssh
printf '%s\n' "$CHAVE_PUBLICA" > /home/factory/.ssh/authorized_keys
chown factory:factory /home/factory/.ssh/authorized_keys
chmod 600 /home/factory/.ssh/authorized_keys
printf '%s\n' 'PasswordAuthentication no' 'KbdInteractiveAuthentication no' 'PermitRootLogin no' 'AllowUsers factory' 'AllowAgentForwarding no' 'MaxStartups 50' 'MaxSessions 50' > /etc/ssh/sshd_config.d/00-pod.conf
mkdir -p /run/sshd
exec /usr/sbin/sshd -D -e
