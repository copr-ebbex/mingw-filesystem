#!/usr/bin/sh
# mingw-find-debuginfo.sh - automagically generate debug info and file list
# for inclusion in an rpm spec file for mingw-* packages.

if [ "$#" -lt 2 ] ; then
    echo "Usage: $0 <BUILDDIR> [TARGET]..."
    exit 1
fi

BUILDDIR=$1
shift
TARGETS="$@"

# Resolve a binutils-like tool for a target.  Targets which are not binutils
# based have no mingw-<tool> analogue (binutils has no AArch64 PE/COFF
# support), so prefer the target's own tool and only fall back to the generic
# one when it is not installed.
resolve_tool() {
	tool=`rpm --eval "%{?$1_$2}"`
	if [ -n "$tool" ] && command -v "$tool" > /dev/null 2>&1 ; then
		echo "$tool"
	else
		echo "mingw-$2"
	fi
}

# %mingw_build_targets may name targets whose macros are not installed; those
# simply have no files in the buildroot, so leave them unregistered.
known_targets=
for target in $TARGETS; do
	triplet=`rpm --eval "%{?${target}_target}"`
	[ -z "$triplet" ] && continue
	known_targets="$known_targets $target"
	eval "${target}_root=\"\$RPM_BUILD_ROOT$(rpm --eval "%{_prefix}")/$triplet\""
	eval "${target}_objdump=$(resolve_tool $target objdump)"
	eval "${target}_objcopy=$(resolve_tool $target objcopy)"
	eval "${target}_nm=$(resolve_tool $target nm)"
done

# Set $objdump, $objcopy and $nm for the target which owns $1.  Files which are
# not below any target prefix keep using the generic tools, as before.
select_tools() {
	objdump=mingw-objdump
	objcopy=mingw-objcopy
	nm=mingw-nm
	for t in $known_targets; do
		eval "root=\$${t}_root"
		# Compare a whole path component, so that x86_64-w64-mingw32
		# does not also claim x86_64-w64-mingw32ucrt files.
		case "$1" in
		    "$root"/*)
			eval "objdump=\$${t}_objdump"
			eval "objcopy=\$${t}_objcopy"
			eval "nm=\$${t}_nm"
			return
			;;
		esac
	done
}

for f in `find $RPM_BUILD_ROOT -type f -name "*.exe" -or -name "*.dll" -or -name "*.pyd"`
do
	select_tools "$f"

	# A binary the tools cannot read used to be skipped silently, which
	# leaves it neither stripped nor accompanied by debug info.
	if ! sections=`$objdump -h $f 2>&1` ; then
		echo "ERROR: $objdump cannot read $f" >&2
		echo "$sections" >&2
		exit 1
	fi

	case $(echo "$sections" | grep -Eo '(debug[\.a-z_]*|gnu.version)') in
	    *debuglink*) continue ;;
	    *debug*) ;;
	    *gnu.version*)
		echo "WARNING: "`echo $f | sed -e "s,^$RPM_BUILD_ROOT/*,/,"`" is already stripped!"
		continue
		;;
	    *) continue ;;
	esac

	echo extracting debug info from $f
	dest=${RPM_BUILD_ROOT}/usr/lib/debug${f/$RPM_BUILD_ROOT/}.debug
	mkdir -p `dirname $dest`
	$objcopy --only-keep-debug $f $dest || :
	pushd `dirname $dest`
	keep_symbols=`mktemp`
	# Not --format=sysv: llvm-nm leaves its Type column empty, which would
	# select no symbols at all and strip the binary bare.  The posix format
	# reports the type as a letter, and both nm implementations agree on it.
	$nm $dest --format=posix --defined-only | awk '$2 ~ /^[TtWw]$/ { print $1 }' | sort > "$keep_symbols"
	debuglink=`basename $dest`
	if ! err=`$objcopy --add-gnu-debuglink=$debuglink --strip-unneeded $f --keep-symbols="$keep_symbols" 2>&1` ; then
		# llvm-objcopy does not implement --keep-symbols for COFF.  Strip
		# without keeping the function symbols rather than leaving the
		# binary unstripped and without a debug link.
		echo "WARNING: $objcopy: $err" >&2
		echo "WARNING: stripping `echo $f | sed -e "s,^$RPM_BUILD_ROOT/*,/,"` without --keep-symbols" >&2
		$objcopy --add-gnu-debuglink=$debuglink --strip-unneeded $f || :
	fi
	rm -f "$keep_symbols"
	popd
done

for target in $known_targets; do
	prefix=`rpm --eval "%{_prefix}/%{${target}_target}"`
	if [ ! -d ${RPM_BUILD_ROOT}/usr/lib/debug/$prefix ] ; then
		continue
	fi
	find ${RPM_BUILD_ROOT}/usr/lib/debug/$prefix -type f -name "*.exe.debug" -or -name "*.dll.debug" -or -name "*.pyd.debug" |
		sed -n -e "s#^$RPM_BUILD_ROOT##p" > $BUILDDIR/${target}-debugfiles.list
        find ${RPM_BUILD_ROOT}/usr/lib/debug/$prefix/* -type d |
		sed -n -e "s#^$RPM_BUILD_ROOT#%dir #p" >> $BUILDDIR/${target}-debugfiles.list
done
