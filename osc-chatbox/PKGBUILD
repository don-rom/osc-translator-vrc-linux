# Maintainer: lemonxah <lemonxah@github>
#
# УВАГА: збирається з ЛОКАЛЬНОГО дерева, а не з GitHub.
# Раніше тут стояло source=("git+https://github.com/lemonxah/osc-chatbox.git"),
# через що makepkg збирав апстрім і будь-які локальні зміни просто зникали з
# готового пакета. Тепер джерело — сама тека з PKGBUILD.
pkgname=osc-chatbox
pkgver=0.1.3
pkgrel=1
pkgdesc="VRChat OSC Chatbox companion for Linux (локальна збірка)"
arch=('x86_64')
url="https://github.com/lemonxah/osc-chatbox"
license=('MIT')
depends=(
    'qt6-base'
    'qt6-declarative'
    'openssl'
)
optdepends=(
    'playerctl: показ поточного треку в модулі «Музика»'
    'python: голосовий перекладач (потрібна тека VRC-Translator)'
)
makedepends=(
    'rust'
    'cargo'
    'cmake'
    'qt6-base'
    'qt6-declarative'
    'clang'
    'pkgconf'
)
source=()
sha256sums=()

# ВАЖЛИВО: збирати з BUILDDIR за межами проєкту, напр.
#     BUILDDIR=~/.cache/osc-chatbox-build makepkg -f
# Без цього makepkg кладе $srcdir у ./src — тобто ПРЯМО В ТЕКУ З КОДОМ — і
# розпаковує туди копію проєкту (звідси й бралася загадкова тека src/osc-chatbox
# на сотні мегабайт). Заразом ./pkg під fakeroot стає нечитабельним для cargo,
# і build.rs падає з "Permission denied".
prepare() {
    rm -rf "$srcdir/$pkgname"
    mkdir -p "$srcdir/$pkgname"
    cp -a "$startdir"/{Cargo.toml,Cargo.lock,build.rs,src,qml} "$srcdir/$pkgname/"
    cp -a "$startdir/$pkgname.desktop" "$startdir/$pkgname.png" "$srcdir/$pkgname/"
    cd "$srcdir/$pkgname"
    export RUSTUP_TOOLCHAIN=stable
    cargo fetch --locked --target "$(rustc -vV | sed -n 's/host: //p')"
}

build() {
    cd "$srcdir/$pkgname"
    export RUSTUP_TOOLCHAIN=stable
    cargo build --frozen --release
}

check() {
    cd "$srcdir/$pkgname"
    export RUSTUP_TOOLCHAIN=stable
    cargo test --frozen --release
}

package() {
    cd "$srcdir/$pkgname"
    install -Dm755 "target/release/$pkgname" "$pkgdir/usr/bin/$pkgname"
    install -Dm644 "$pkgname.desktop" "$pkgdir/usr/share/applications/$pkgname.desktop"
    install -Dm644 "$pkgname.png" "$pkgdir/usr/share/pixmaps/$pkgname.png"
}
