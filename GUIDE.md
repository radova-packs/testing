
# mendaftarkan dan mengaktifkan MORGAN

ke `pacman` di mesin Arch Linux Anda** (atau mengotomatiskan setup klien), ikuti langkah berikut:

1. **Download dan daftarkan GPG public key:** Memerlukan koneksi internet & sudo.
Unduh `public-key.asc` dari endpoint `REPO_BASEURI` Anda, lalu masukkan dan tandatangani secara lokal di keyring `pacman`:

[unduh](https://github.com/radova-packs/testing/releases/download/keyring/public-key.asc)

```bash
curl -I "https://radova-packs.github.io/testing/public-key.asc"
sudo pacman-key --add public-key.asc
sudo pacman-key --lsign-key "5045B20C39A50EED93EEB402B8156841F6AA42A7"

```

*Verification:* Jalankan 

```bash
sudo pacman-key --list-keys "5045B20C39A50EED93EEB402B8156841F6AA42A7"
``` 
dan pastikan kunci muncul di daftar keyring lokal.


2. **Tambahkan repository [venusta] ke /etc/pacman.conf:** Gunakan $arch agar otomatis mengarah ke x86_64.
Buka `/etc/pacman.conf` dan tambahkan blok berikut (ganti `<REPO_BASEURI>` dengan nilai variable `REPO_BASEURI` Anda, misalnya `[https://radova-packs.github.io/testing/](https://radova-packs.github.io/testing/)`):

```ini
[venusta]
SigLevel = Required DatabaseOptional
Server = https://radova-packs.github.io/testing/$arch

```

*Verification:* Jalankan `grep -A 2 '\[venusta\]' /etc/pacman.conf` untuk memastikan blok konfigurasi tersimpan dengan sintaks valid.


3. **Sinkronkan database dan instal paket:** Uji koneksi ke repository dan release assets.
Perbarui database paket `pacman` lalu coba instal paket dari repository VENUSTA (misalnya `niri`):

```bash
sudo pacman -Syu
sudo pacman -S niri

```

*Verification:* `pacman` mengunduh database `morga.db` tanpa error verifikasi signature dan berhasil menginstal paket target.


### Catatan Penting Saat Menguji ke `pacman`

* **Pastikan `repack.yml` sudah pernah sukses dijalankan:** Database (`morga.db` / `venusta.files`) harus sudah ter-deploy ke `REPO_BASEURI` dan file `.pkg.tar.zst` (beserta `.sig` jika ditandatangani) sudah tersedia di lokasi yang direferensikan database.
* **Sinkronisasi URL paket vs lokasi di GitHub Releases:** Jika file `.pkg.tar.zst` disimpan di GitHub Releases (bukan di folder `$arch` yang sama dengan `morga.db` di GitHub Pages), pastikan entri/URL di database `repo-add` atau struktur path hosting Anda memang dapat dijangkau saat `pacman -S` berjalan—jika tidak, `pacman` akan gagal mengunduh file `.pkg.tar.zst`.