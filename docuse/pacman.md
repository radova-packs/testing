
# Mendaftarkan Repo Testing Radova


1. **Download dan daftarkan GPG public key:** Memerlukan koneksi internet & sudo.
Unduh `public-key.asc` dari endpoint `REPO_BASEURI` Anda, lalu masukkan dan tandatangani secara lokal di keyring `pacman`:


```bash
curl -I "https://radova-packs.github.io/testing/public-key.asc"
sudo pacman-key --add public-key.asc
sudo pacman-key --lsign-key "5045B20C39A50EED93EEB402B8156841F6AA42A7"

```

**Verification:** Jalankan 

```bash
sudo pacman-key --list-keys "5045B20C39A50EED93EEB402B8156841F6AA42A7"
``` 

dan pastikan kunci muncul di daftar keyring lokal.


2. **Tambahkan repository [radova] ke /etc/pacman.conf:** 
Gunakan $arch agar otomatis mengarah ke x86_64.

Buka `/etc/pacman.conf` dan tambahkan blok berikut 

```ini
[radova]
SigLevel = Required DatabaseOptional
Server = https://radova-packs.github.io/testing/$arch

```

**Verification:** 
Jalankan `grep -A 2 '\[radova\]' /etc/pacman.conf` untuk memastikan blok konfigurasi tersimpan dengan sintaks valid.


3. **Sinkronkan database dan instal paket:** 
Uji koneksi ke repository dan release assets.

```bash
sudo pacman -Syu
sudo pacman -S niri

```

**Verification:** 
`pacman` mengunduh database `radpva.db` tanpa error verifikasi signature dan berhasil menginstal paket target.


