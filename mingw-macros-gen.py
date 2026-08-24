#!/usr/bin/env python3
"""Generate the Fedora MinGW rpm macro files from one table of targets.

Usage:  python3 mingw-macros-gen.py OUTDIR

Writes macros.mingw (the dispatcher) plus one macros.<target> per target
into OUTDIR.  The four per-target files are ~90% identical after token
substitution; every real difference between them is a column in the
TARGETS table below, and the shared text lives in the template blocks
that follow it.

The contract of this generator is semantic equivalence with the
historically grown files it replaced; byte fidelity (and the machinery
that reproduced the old whitespace accidents) was dropped once the
transition was done.  Formatting is uniform: definition rows start their
value at column 28, every line-continuation backslash sits one space
after the content, and every file ends with exactly one newline.

Tokens used in the templates: @n@ target name, @N@ env-var prefix,
@k@ build-condition knob, @t@ triplet, @g@ triplet in the gcc libdir,
@d@ description text, @sed@ the pkg_name sed expression.
"""

import os
import sys

# ---------------------------------------------------------------------------
# Target table
# ---------------------------------------------------------------------------

# Tool macros: the binutils targets ship the full set; ucrtarm64 is llvm-tools
# based and has no dllwrap, gcov, gprof or windmc.
TOOLS_BINUTILS = [
    'addr2line', 'ar', 'as', 'dlltool', 'dllwrap', 'gcov', 'gprof', 'ld',
    'nm', 'objcopy', 'objdump', 'ranlib', 'readelf', 'size', 'strings',
    'strip', 'windmc', 'windres',
]
TOOLS_LLVM = [t for t in TOOLS_BINUTILS
              if t not in ('dllwrap', 'gcov', 'gprof', 'windmc')]

TARGETS = [
    dict(
        name='mingw32', envvar='MINGW32', knob='win32',
        triplet='i686-w64-mingw32', gccdir='i686-w64-mingw32',
        header='# RPM macros for Fedora MinGW.',
        pkg_name_sed="sed -E 's/^(mingw-|)/mingw32-/'",
        toolchains=('gcc', 'clang'),      # toolchain columns in the file
        clang_drivers=True,               # clang column: packaged supplement drivers
        fortran=True,                     # fflags row, FFLAGS/FCFLAGS in env+meson
        tools=TOOLS_BINUTILS,
        personalitydir=True,              # %<t>_pkgconfig_personalitydir row
        cmake_libdir=False,               # -DCMAKE_INSTALL_LIBDIR in cmake_generic
        qmake_qt5=True, qmake_qt6=True,   # per-target qmake macros
        qmake_ladder=True,                # membership in the dispatcher qmake ladders
        desc='Win32 (32 bit Windows)',
        build_default='1', build_comment=None, toolchain_default='gcc',
    ),
    dict(
        name='mingw64', envvar='MINGW64', knob='win64',
        triplet='x86_64-w64-mingw32', gccdir='x86_64-w64-mingw32',
        header='# RPM macros for Fedora MinGW.',
        pkg_name_sed="sed -E 's/^(mingw-|)/mingw64-/'",
        toolchains=('gcc', 'clang'),
        clang_drivers=True,
        fortran=True,
        tools=TOOLS_BINUTILS,
        personalitydir=True,
        cmake_libdir=False,
        qmake_qt5=True, qmake_qt6=True,
        qmake_ladder=True,
        desc='Win64 (64 bit Windows)',
        build_default='1', build_comment=None, toolchain_default='gcc',
    ),
    dict(
        name='ucrt64', envvar='UCRT64', knob='ucrt64',
        triplet='x86_64-w64-mingw32ucrt', gccdir='x86_64-w64-mingw32ucrt',
        header='# RPM macros for Fedora MinGW UCRT64.',
        pkg_name_sed="sed 's/^mingw-/ucrt64-/'",
        toolchains=('gcc', 'clang'),
        clang_drivers=False,              # no ucrt64 wrapper drivers packaged yet
        fortran=False,
        tools=TOOLS_BINUTILS,
        personalitydir=True,
        cmake_libdir=True,
        qmake_qt5=True, qmake_qt6=False,
        qmake_ladder=True,
        desc='UCRT64 (64 bit Windows, UCRT)',
        build_default='0', build_comment=None, toolchain_default='gcc',
    ),
    dict(
        name='ucrtarm64', envvar='UCRTARM64', knob='ucrtarm64',
        triplet='aarch64-w64-mingw32', gccdir=None,
        header='# RPM macros for Fedora MinGW UCRT ARM64 (aarch64-w64-mingw32).\n'
               '# This target is clang/lld based: GNU binutils has no usable AArch64 PE/COFF\n'
               '# support.  The drivers live in ucrtarm64-clang and ucrtarm64-llvm-tools.',
        pkg_name_sed="sed 's/^mingw-/ucrtarm64-/'",
        toolchains=('clang',),
        clang_drivers=True,
        fortran=False,
        tools=TOOLS_LLVM,
        personalitydir=False,
        cmake_libdir=True,
        qmake_qt5=False, qmake_qt6=False,
        qmake_ladder=False,
        desc='Windows on ARM64',
        build_default='0',
        build_comment='# Windows on ARM64, clang/lld based.  Opt-in per package.',
        toolchain_default='clang',
    ),
]


def sub(text, t):
    """Expand the @token@s for one target."""
    for token, key in (('@n@', 'name'), ('@N@', 'envvar'), ('@k@', 'knob'),
                       ('@t@', 'triplet'), ('@g@', 'gccdir'), ('@d@', 'desc'),
                       ('@sed@', 'pkg_name_sed')):
        if t[key] is not None:
            text = text.replace(token, t[key])
    return text


# ---------------------------------------------------------------------------
# Per-target file (macros.<target>)
# ---------------------------------------------------------------------------

# Definition rows ("%<t>_foo   value") start the value at column 28, with at
# least one space when the macro name overflows.
VALUE_COL = 28


def row(t, macro, value):
    macro = sub('%' + macro, t)
    return macro + ' ' * max(1, VALUE_COL - len(macro)) + sub(value, t) + '\n'


PATHS = [
    ('sysroot',        '%{_prefix}/%{@n@_target}/sys-root'),
    ('prefix',         '%{@n@_sysroot}/mingw'),
    ('exec_prefix',    '%{@n@_prefix}'),
    ('bindir',         '%{@n@_exec_prefix}/bin'),
    ('sbindir',        '%{@n@_exec_prefix}/sbin'),
    ('libexecdir',     '%{@n@_exec_prefix}/libexec'),
    ('libdir',         '%{@n@_exec_prefix}/lib'),
    ('datadir',        '%{@n@_prefix}/share'),
    ('docdir',         '%{@n@_prefix}/share/doc'),
    ('infodir',        '%{@n@_prefix}/share/info'),
    ('mandir',         '%{@n@_prefix}/share/man'),
    ('sysconfdir',     '%{@n@_prefix}/etc'),
    ('sharedstatedir', '%{@n@_prefix}/com'),
    ('localstatedir',  '%{@n@_prefix}/var'),
    ('includedir',     '%{@n@_prefix}/include'),
]

# Toolchain columns: items are either comment lines or (macro, value) rows.
TOOLCHAIN_GCC_CLANG = [
    '# Toolchain columns.  %mingw_toolchain_@k@ (macros.mingw) selects one; gcc',
    '# is the default and matches the historical macros exactly.  The clang column',
    '# drives the distribution clang at this triplet with the GNU runtimes',
    '# (libgcc/libstdc++); a package opting in must BuildRequire clang and lld.',
    ('__@n@_cc_gcc',      '%{@n@_target}-gcc'),
    ('__@n@_cxx_gcc',     '%{@n@_target}-g++'),
    ('__@n@_cpp_gcc',     '%{@n@_target}-gcc -E'),
    ('__@n@_cflags_gcc',  '%{@n@_cppflags} -O2 -g -pipe -Wall -Wp,-D_FORTIFY_SOURCE=2 -fexceptions --param=ssp-buffer-size=4'),
    ('__@n@_ldflags_gcc', '-fstack-protector -lssp'),
    ('__@n@_crossfile_gcc', 'toolchain-@n@.meson'),
    '# -B: libgcc.a and crtbegin.o live outside the sysroot, in the GCC directory.',
    '# Empty when the target gcc is not installed, so the flag must vanish with it.',
    ('__@n@_gccdir',      '%(d=$(ls -d %{_prefix}/lib/gcc/@g@/* 2>/dev/null | head -n 1); test -n "$d" && echo "-B$d -L$d")'),
    ('__@n@_cc_clang',    'clang --target=%{@n@_target} --sysroot=%{@n@_prefix} -fuse-ld=lld %{__@n@_gccdir} -Qunused-arguments'),
    '# -isystem: clang derives its libstdc++ triplet directory from the normalized',
    '# triple, which folds ucrt64 into mingw64.  Name the directory explicitly; a',
    '# no-op where the derived guess is already right (mingw32, mingw64).',
    ('__@n@_cxx_clang',   'clang++ --target=%{@n@_target} --sysroot=%{@n@_prefix} -fuse-ld=lld %{__@n@_gccdir} -Qunused-arguments -isystem %{@n@_prefix}/include/c++/%{@n@_target}'),
    ('__@n@_cpp_clang',   'clang --target=%{@n@_target} --sysroot=%{@n@_prefix} -E'),
    '# No --param=ssp-buffer-size (GCC only).  No -lssp: the driver re-adds it',
    '# itself under -fstack-protector.',
    ('__@n@_cflags_clang',  '%{@n@_cppflags} -O2 -g -pipe -Wall -Wp,-D_FORTIFY_SOURCE=2 -fexceptions'),
    ('__@n@_ldflags_clang', '-fstack-protector'),
    ('__@n@_crossfile_clang', 'toolchain-@n@-clang.meson'),
]

# The gcc column of TOOLCHAIN_GCC_CLANG, paired with a clang column naming
# the packaged @t@-* supplement drivers (@n@-clang) instead of driving the
# distribution clang directly.  The drivers carry the sysroot and select the
# LLVM runtime stack (compiler-rt, libunwind) themselves, so the -B/-L GCC
# directory plumbing disappears with them.
TOOLCHAIN_GCC_CLANG_DRIVERS = [
    '# Toolchain columns.  %mingw_toolchain_@k@ (macros.mingw) selects one; gcc',
    '# is the default and matches the historical macros exactly.  The clang column',
    '# names the packaged @t@-* supplement drivers (@n@-clang),',
    '# which carry the sysroot and the LLVM runtime selection (compiler-rt,',
    '# libunwind) themselves; a package opting in must BuildRequire @n@-clang.',
    ('__@n@_cc_gcc',      '%{@n@_target}-gcc'),
    ('__@n@_cxx_gcc',     '%{@n@_target}-g++'),
    ('__@n@_cpp_gcc',     '%{@n@_target}-gcc -E'),
    ('__@n@_cflags_gcc',  '%{@n@_cppflags} -O2 -g -pipe -Wall -Wp,-D_FORTIFY_SOURCE=2 -fexceptions --param=ssp-buffer-size=4'),
    ('__@n@_ldflags_gcc', '-fstack-protector -lssp'),
    ('__@n@_crossfile_gcc', 'toolchain-@n@.meson'),
    ('__@n@_cc_clang',    '%{@n@_target}-clang'),
    ('__@n@_cxx_clang',   '%{@n@_target}-clang++'),
    ('__@n@_cpp_clang',   '%{@n@_target}-clang -E'),
    '# No --param=ssp-buffer-size=4 (GCC only).  -Qunused-arguments: the drivers',
    '# always emit the link-only runtime flags, which meson turns into hard probe',
    '# failures under its -Werror=unused-command-line-argument.',
    ('__@n@_cflags_clang',  '%{@n@_cppflags} -O2 -g -pipe -Wall -Wp,-D_FORTIFY_SOURCE=2 -fexceptions -Qunused-arguments'),
    '# Empty: no column enables stack-protector codegen in cflags, and a bare',
    '# link-time -fstack-protector only makes clang add -lssp -lssp_nonshared,',
    '# which exist for these targets only as mingw-gcc\'s real libssp.  ucrtarm64',
    '# absorbs the same flag with empty stubs in its crt; win32/win64 have no',
    '# stubs, so the flag goes instead.',
    ('__@n@_ldflags_clang', '%{nil}'),
    ('__@n@_crossfile_clang', 'toolchain-@n@-clang.meson'),
]

TOOLCHAIN_CLANG_ONLY = [
    '# Toolchain columns.  This target is clang-only: the clang column names the',
    '# packaged @t@-* drivers (@n@-clang), which carry the',
    '# sysroot and the LLVM runtime selection themselves.  There is no gcc column.',
    ('__@n@_cc_clang',  '%{@n@_target}-clang'),
    ('__@n@_cxx_clang', '%{@n@_target}-clang++'),
    ('__@n@_cpp_clang', '%{@n@_target}-clang -E'),
    '# No --param=ssp-buffer-size=4: a GCC option which clang does not implement.',
    '# -Qunused-arguments: the drivers always emit the link-only runtime flags,',
    '# which meson turns into hard probe failures (the glib2 trap).',
    ('__@n@_cflags_clang', '%{@n@_cppflags} -O2 -g -pipe -Wall -Wp,-D_FORTIFY_SOURCE=2 -fexceptions -Qunused-arguments'),
    '# No -lssp: clang adds -lssp -lssp_nonshared itself under -fstack-protector.',
    '# An explicit -l in LDFLAGS makes libtool degrade shared builds to static.',
    ('__@n@_ldflags_clang', '-fstack-protector'),
    ('__@n@_crossfile_clang', 'toolchain-@n@.meson'),
]

ENV_HEAD = r'''%@n@_env unset $(/usr/bin/env | grep -E '^(\w+)=(.*)$' | grep -Evw 'PWD|USER|LANG' | /usr/bin/cut -d= -f1); \
  if test -z "$PATH_ORIG" ; then \
    PATH_ORIG="$PATH"; export PATH_ORIG; \
  fi; \
  PATH="%{@n@_bindir}:$PATH_ORIG"; export PATH; \
  HOST_CC=gcc; export HOST_CC; \
  unset PKG_CONFIG_PATH; \
  _PREFIX="%{_bindir}/%{@n@_target}-"; \
  for i in `ls -1 ${_PREFIX}* | grep -v 'gcc-'`; do \
    x=`echo $i|sed "s,${_PREFIX},,"|tr "a-z+-." "A-ZX__"`; \
    declare -x $x="$i" ; export $x; \
  done; \
  unset _PREFIX; \
  CC="${@N@_CC:-%@n@_cc}"; export CC; \
  CFLAGS="${@N@_CFLAGS-%@n@_cflags}"; export CFLAGS; \
  CPPFLAGS="${@N@_CPPFLAGS-%@n@_cppflags}"; export CPPFLAGS; \
  __@n@_cxx1="%{@n@_cxx}"; __@n@_cxx1="${__@n@_cxx1%%%% *}"; \
  if command -v "$__@n@_cxx1" >/dev/null 2>&1; then \
    CXX="${@N@_CXX:-%@n@_cxx}"; export CXX; \
    CXXFLAGS="${@N@_CXXFLAGS-%@n@_cflags}"; export CXXFLAGS; \
  else \
    CXX=; export CXX; \
    ac_cv_prog_CXX=no; export ac_cv_prog_CXX; \
    CXXFLAGS=; export CXXFLAGS; \
  fi; \
'''

ENV_FORTRAN = r'''  FFLAGS="${@N@_FFLAGS-%@n@_fflags}"; export FFLAGS; \
  FCFLAGS="${@N@_FCFLAGS-%@n@_fflags}"; export FCFLAGS; \
'''

ENV_TAIL = r'''  LDFLAGS="${@N@_LDFLAGS:-%@n@_ldflags}"; export LDFLAGS; \
  RUSTFLAGS="${@N@_RUSTFLAGS:-%@n@_rustflags}"; export RUSTFLAGS; \
  for i in `ls %{@n@_bindir}/*|grep -- "-config\$"` ; do \
    x=`basename $i|tr "a-z+-." "A-ZX_"`; \
    declare -x $x="$i" ; export $x; \
  done; \
  unset x i
'''

PKG_CONFIG = '''%@n@_pkg_config %{@n@_target}-pkg-config "$@"
'''

PERSONALITYDIR = '''%@n@_pkgconfig_personalitydir %{@n@_datadir}/pkgconfig/personality.d
'''

CONFIGURE = r'''%@n@_configure %{@n@_env} ; \
  __@n@_topdir=.; if ! test -x configure; then __@n@_topdir=..; fi; \\\
  $__@n@_topdir/configure \\\
	--host=%{@n@_host} \\\
	--build=%_build \\\
	--target=%{@n@_target} \\\
	--prefix=%{@n@_prefix} \\\
	--exec-prefix=%{@n@_exec_prefix} \\\
	--bindir=%{@n@_bindir} \\\
	--sbindir=%{@n@_sbindir} \\\
	--sysconfdir=%{@n@_sysconfdir} \\\
	--datadir=%{@n@_datadir} \\\
	--includedir=%{@n@_includedir} \\\
	--libdir=%{@n@_libdir} \\\
	--libexecdir=%{@n@_libexecdir} \\\
	--localstatedir=%{@n@_localstatedir} \\\
	--sharedstatedir=%{@n@_sharedstatedir} \\\
	--mandir=%{@n@_mandir} \\\
	--infodir=%{@n@_infodir} \\\
	${MINGW_CONFIGURE_ARGS} \\\
	${@N@_CONFIGURE_ARGS} "$@"
'''

MAKE = r'''%@n@_make %{@n@_env} ; \
  make \\\
	prefix=%{@n@_prefix} \\\
	exec_prefix=%{@n@_exec_prefix} \\\
	bindir=%{@n@_bindir} \\\
	sbindir=%{@n@_sbindir} \\\
	sysconfdir=%{@n@_sysconfdir} \\\
	datadir=%{@n@_datadir} \\\
	includedir=%{@n@_includedir} \\\
	libdir=%{@n@_libdir} \\\
	libexecdir=%{@n@_libexecdir} \\\
	localstatedir=%{@n@_localstatedir} \\\
	sharedstatedir=%{@n@_sharedstatedir} \\\
	mandir=%{@n@_mandir} \\\
	infodir=%{@n@_infodir} "$@"
'''

CMAKE_HEAD = r'''%@n@_cmake_generic %{@n@_env} ; \
  PKG_CONFIG_LIBDIR="%{@n@_libdir}/pkgconfig:%{@n@_datadir}/pkgconfig"; export PKG_CONFIG_LIBDIR; \
  if test -f CMakeLists.txt; then __@n@_topdir=.; \\\
  elif test -f ../CMakeLists.txt; then __@n@_topdir=..; \\\
  else __@n@_topdir=""; fi; \\\
  if test "${MINGW_CMAKE_NO_VERBOSE}" == "" ; then \
    @N@_CMAKE_ARGS="${@N@_CMAKE_ARGS} -DCMAKE_VERBOSE_MAKEFILE=ON" \
  fi \
  PATH=%{_prefix}/%{@n@_target}/bin:$PATH %__cmake \\\
        -DCMAKE_TOOLCHAIN_FILE=/usr/share/mingw/toolchain-@n@.cmake \\\
        -DBUILD_SHARED_LIBS:BOOL=ON \\\
        -DSYSCONF_INSTALL_DIR:PATH=%{@n@_sysconfdir} \\\
        -DSHARE_INSTALL_PREFIX:PATH=%{@n@_datadir} \\\
        -DCMAKE_INSTALL_PREFIX:PATH=%{@n@_prefix} \\\
'''

CMAKE_LIBDIR = r'''        -DCMAKE_INSTALL_LIBDIR:PATH=%{@n@_libdir} \\\
'''

CMAKE_TAIL = r'''        ${MINGW_CMAKE_ARGS} \\\
        ${@N@_CMAKE_ARGS} \\\
        "$@" $__@n@_topdir

%@n@_cmake \
  @N@_CMAKE_ARGS="-DINCLUDE_INSTALL_DIR:PATH=%{@n@_includedir} ${@N@_CMAKE_ARGS}" \
  %@n@_cmake_generic
'''

QMAKE_QT5 = '''%@n@_qmake_qt5 /usr/bin/@n@-qmake-qt5
'''

QMAKE_QT6 = '''%@n@_qmake_qt6 /usr/bin/%{@n@_target}-qmake-qt6
'''

MESON_HEAD = r'''%@n@_meson %{@n@_env} ; \
  unset CC CFLAGS CPPFLAGS CXX CXXFLAGS LD LDFLAGS; \\\
  CFLAGS="${@N@_CFLAGS-%@n@_cflags}"; export CFLAGS; \\\
  CPPFLAGS="${@N@_CPPFLAGS-%@n@_cppflags}"; export CPPFLAGS; \\\
'''

# Single (not triple) trailing backslashes, unlike the surrounding lines.
MESON_FORTRAN = r'''  FFLAGS="${@N@_FFLAGS-%@n@_fflags}"; export FFLAGS; \
  FCFLAGS="${@N@_FCFLAGS-%@n@_fflags}"; export FCFLAGS; \
'''

MESON_TAIL = r'''  LDFLAGS="${@N@_LDFLAGS:-%@n@_ldflags}"; export LDFLAGS; \\\
  if test -f meson.build; then __@n@_topdir=.; \\\
  elif test -f ../meson.build; then __@n@_topdir=..; \\\
  else __@n@_topdir=""; fi; \\\
  %__meson setup \\\
        --cross-file /usr/share/mingw/%{expand:%%{__@n@_crossfile_%{mingw_toolchain_@k@}}} \\\
        --default-library shared \\\
        --prefix %{@n@_prefix} \\\
        --bindir %{@n@_bindir} \\\
        --sbindir %{@n@_sbindir} \\\
        --sysconfdir %{@n@_sysconfdir} \\\
        --datadir %{@n@_datadir} \\\
        --includedir %{@n@_includedir} \\\
        --libdir %{@n@_libdir} \\\
        --libexecdir %{@n@_libexecdir} \\\
        --localstatedir %{@n@_localstatedir} \\\
        --sharedstatedir %{@n@_sharedstatedir} \\\
        --mandir %{@n@_mandir} \\\
        --infodir %{@n@_infodir} \\\
        ${MINGW_MESON_ARGS} \\\
        ${@N@_MESON_ARGS} \\\
        "$@" $__@n@_topdir
'''

DESCRIPTION = r'''%@n@_description This is the cross-compiled version of this library / tool.\
You should only install this package if you want to cross-compile programs for \
@d@.
'''

DEBUG_LINES = [
    '%@n@_debug_package',
    '%package -n %{@n@_pkg_name}-debuginfo',
    'Summary: Debug information for package %{@n@_pkg_name}',
    'Group: Development/Debug',
    'BuildArch: noarch',
    '%description -n %{@n@_pkg_name}-debuginfo',
    'This package provides debug information for package %{@n@_pkg_name}.',
    'Debug information is useful when developing applications that use this',
    'package or when debugging this package.',
    '%files -n %{@n@_pkg_name}-debuginfo -f @n@-debugfiles.list',
    '%defattr(-,root,root,-)',
]


def debug_package(t):
    out = [sub(line, t) + ' \\\n' for line in DEBUG_LINES]
    out.append('%{nil}\n')
    return ''.join(out)


def gen_target(t):
    o = [t['header'] + '\n', '\n']
    o.append(row(t, '@n@_pkg_name', '%(echo %{name} | @sed@)'))
    o.append(row(t, '@n@_target', '@t@'))
    o.append('\n# Paths.\n')
    for suffix, value in PATHS:
        o.append(row(t, '@n@_' + suffix, value))
    o.append('\n# Build macros.\n')
    o.append(row(t, '@n@_host', '%{@n@_target}'))
    o.append('\n')
    if 'gcc' not in t['toolchains']:
        block = TOOLCHAIN_CLANG_ONLY
    elif t['clang_drivers']:
        block = TOOLCHAIN_GCC_CLANG_DRIVERS
    else:
        block = TOOLCHAIN_GCC_CLANG
    for item in block:
        o.append(sub(item, t) + '\n' if isinstance(item, str) else row(t, *item))
    o.append('\n')
    o.append(row(t, '@n@_cflags', '%{expand:%%{__@n@_cflags_%{mingw_toolchain_@k@}}}'))
    o.append(row(t, '@n@_cppflags', '%{nil}'))
    if t['fortran']:
        o.append(row(t, '@n@_fflags', '-O2 -g -pipe -Wall -Wp,-D_FORTIFY_SOURCE=2 -fexceptions --param=ssp-buffer-size=4'))
    o.append(row(t, '@n@_ldflags', '%{expand:%%{__@n@_ldflags_%{mingw_toolchain_@k@}}}'))
    o.append(row(t, '@n@_rustflags', '-Copt-level=3 -Cdebuginfo=2 -Ccodegen-units=1 -Cforce-frame-pointers=yes --cap-lints=warn'))
    o.append('\n')
    for tool in ('cc', 'cxx', 'cpp'):
        o.append(row(t, '@n@_' + tool, '%{expand:%%{__@n@_' + tool + '_%{mingw_toolchain_@k@}}}'))
    for tool in t['tools']:
        o.append(row(t, '@n@_' + tool, '%{@n@_target}-' + tool))
    o.append('\n')
    o.append(sub(ENV_HEAD
                 + (ENV_FORTRAN if t['fortran'] else '')
                 + ENV_TAIL, t))
    o.append('\n')
    o.append(sub(PKG_CONFIG + (PERSONALITYDIR if t['personalitydir'] else ''), t))
    o.append('\n')
    o.append(sub(CONFIGURE, t))
    o.append('\n')
    o.append(sub(MAKE, t))
    o.append('\n')
    o.append(sub(CMAKE_HEAD
                 + (CMAKE_LIBDIR if t['cmake_libdir'] else '')
                 + CMAKE_TAIL, t))
    o.append('\n')
    if t['qmake_qt5']:
        o.append(sub(QMAKE_QT5, t))
        o.append('\n')
    if t['qmake_qt6']:
        o.append(sub(QMAKE_QT6, t))
        o.append('\n')
    o.append(sub(MESON_HEAD
                 + (MESON_FORTRAN if t['fortran'] else '')
                 + MESON_TAIL, t))
    o.append('\n')
    o.append(sub(DESCRIPTION, t))
    o.append('\n')
    o.append(debug_package(t))
    return ''.join(o)


# ---------------------------------------------------------------------------
# Dispatcher file (macros.mingw)
# ---------------------------------------------------------------------------

def drow(macro, value):
    return macro + ' ' * max(1, VALUE_COL - len(macro)) + value


# One line of a %if ladder: the trailing backslash sits one space after the
# content, like every other continuation in these files.
def ladder_line(tpl, t=None):
    return (tpl if t is None else sub(tpl, t)) + ' \\'


def ladder(macro, stanza, targets, extra_head=()):
    lines = [ladder_line('%' + macro),
             ladder_line('run_' + macro + '()'),
             ladder_line('{')]
    lines += [ladder_line(line) for line in extra_head]
    for t in targets:
        lines += [ladder_line(tpl, t) for tpl in stanza]
    lines += [ladder_line('}'), 'run_' + macro]
    return lines


def builddir_stanza(body):
    """The mkdir/pushd/popd stanza shared by the build-dir ladders."""
    return [
        '%if 0%{?mingw_build_@k@} == 1',
        'mkdir -p build_@k@$MINGW_BUILDDIR_SUFFIX',
        'pushd build_@k@$MINGW_BUILDDIR_SUFFIX',
        body,
        'popd',
        '%endif',
    ]


GNUCONFIG_HACK = [
    '[ "%_configure_gnuconfig_hack" = 1 ] && for i in $(find . -name config.guess -o -name config.sub) ; do',
    '    [ -f /usr/lib/rpm/redhat/$(basename $i) ] && %{__rm} -f $i && %{__cp} -fv /usr/lib/rpm/redhat/$(basename $i) $i ;',
    'done ;',
]


def gen_mingw():
    qmake_targets = [t for t in TARGETS if t['qmake_ladder']]
    L = ['# RPM macros for the Fedora MinGW Cross Compiler collection', '']

    L.append(drow('%mingw_build_targets', ' '.join(t['name'] for t in TARGETS)))
    for t in TARGETS:
        if t['build_comment']:
            L.append(t['build_comment'])
        L.append(drow('%mingw_build_' + t['knob'], t['build_default']))
    L += ['',
          '# Toolchain per target: gcc or clang.  gcc is the GNU toolchain the targets',
          '# have always used; clang drives the distribution clang/lld at the same',
          '# triplet with the GNU runtimes.  Opt in per package (with the matching',
          '# BuildRequires: clang lld) or per build with --define.  ucrtarm64 is',
          '# clang-only.']
    for t in TARGETS:
        L.append(drow('%mingw_toolchain_' + t['knob'], t['toolchain_default']))
    L += ['',
          drow('%mingw_strip', 'mingw-strip'),
          drow('%mingw_objdump', 'mingw-objdump'),
          drow('%mingw_objcopy', 'mingw-objcopy'),
          drow('%mingw_nm', 'mingw-nm'),
          '',
          drow('%mingw_finddebuginfo', '%{_rpmconfigdir}/mingw-find-debuginfo.sh'),
          '',
          drow('%mingw_find_lang', '%{_rpmconfigdir}/mingw-find-lang.sh %{buildroot}'),
          '',
          drow('%mingw_debug_install_post',
               '%{mingw_finddebuginfo} %{_builddir}/%{?buildsubdir} %{mingw_build_targets}'),
          '']

    L += [ladder_line('%mingw_debug_package'),
          ladder_line('%global __debug_package 1')]
    for t in TARGETS:
        L += [ladder_line('%if 0%{?mingw_build_@k@} == 1', t),
              ladder_line('%{?@n@_debug_package}', t),
              ladder_line('%endif')]
    L += ['%{nil}', '']

    L += [ladder_line('%mingw_package_header'),
          ladder_line('%global __strip %{mingw_strip}'),
          ladder_line('%global __objdump %{mingw_objdump}'),
          ladder_line('%global __debug_install_post %%{mingw_debug_install_post}')]
    for t in TARGETS:
        if t['toolchains'] == ('clang',):   # binutils cannot strip AArch64 PE
            L += [ladder_line('%if 0%{?mingw_build_@k@} == 1', t),
                  ladder_line('%global __brp_strip %{nil}'),
                  ladder_line('%global __brp_strip_static_archive %{nil}'),
                  ladder_line('%global __brp_strip_lto %{nil}'),
                  ladder_line('%endif')]
    L += ['%{nil}', '',
          '# The brp strip passes run binutils strip over the whole buildroot.  It cannot',
          '# read AArch64 PE, rewrites the archives anyway, and loses the ar symbol',
          '# index.  mingw-find-debuginfo.sh strips the PE binaries per target instead.',
          '']

    L += ladder('mingw_configure', builddir_stanza('    %{?@n@_configure} "$@"'),
                TARGETS, extra_head=GNUCONFIG_HACK)
    L += ['']

    L += ladder('mingw_make', [
        '%if 0%{?mingw_build_@k@} == 1',
        '%{@n@_env}',
        '%{__make} -C build_@k@$MINGW_BUILDDIR_SUFFIX "$@" $@N@_MAKE_ARGS',
        '%endif',
    ], TARGETS)
    L += ['']

    L += ladder('mingw_cmake', builddir_stanza('    %{?@n@_cmake "$@"}'), TARGETS)
    L += ['', '']

    L += ladder('mingw_qmake_qt5',
                builddir_stanza('    %{?@n@_qmake_qt5} "$@"'), qmake_targets)
    L += ['', '']

    # Only targets that ship a qmake-qt6: an arm without the macro would
    # silently create an empty build directory and run nothing.
    L += ladder('mingw_qmake_qt6',
                builddir_stanza('    %{?@n@_qmake_qt6} "$@"'),
                [t for t in TARGETS if t['qmake_qt6']])
    L += ['', '']

    L += ladder('mingw_meson', builddir_stanza('    %{?@n@_meson "$@"}'), TARGETS)
    L += ['']

    L += ladder('mingw_ninja', [
        '%if 0%{?mingw_build_@k@} == 1',
        'ninja -C build_@k@$MINGW_BUILDDIR_SUFFIX "$@" $@N@_NINJA_ARGS',
        '%endif',
    ], TARGETS)
    L += ['']

    L += ladder('mingw_ninja_install', [
        '%if 0%{?mingw_build_@k@} == 1',
        'DESTDIR=%{buildroot} ninja -C build_@k@$MINGW_BUILDDIR_SUFFIX install',
        '%endif',
    ], TARGETS)
    L += ['', '']

    L += [drow('%mingw_make_build',
               '%mingw_make %{_make_output_sync} %{?_smp_mflags} %{_make_verbose}'),
          drow('%mingw_make_install',
               '%mingw_make install DESTDIR=%{?buildroot} INSTALL="%{__install} -p"')]
    return '\n'.join(L) + '\n'


# ---------------------------------------------------------------------------
# Writer
# ---------------------------------------------------------------------------

def main():
    if len(sys.argv) != 2:
        sys.exit('usage: mingw-macros-gen.py OUTDIR')
    outdir = sys.argv[1]
    os.makedirs(outdir, exist_ok=True)
    files = {'macros.mingw': gen_mingw()}
    for t in TARGETS:
        files['macros.' + t['name']] = gen_target(t)
    for name, content in files.items():
        with open(os.path.join(outdir, name), 'w') as f:
            f.write(content)
        print('wrote %s (%d bytes)' % (os.path.join(outdir, name), len(content)))


if __name__ == '__main__':
    main()
