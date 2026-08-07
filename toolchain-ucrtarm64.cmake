SET(CMAKE_SYSTEM_NAME Windows)
SET(CMAKE_SYSTEM_PROCESSOR ARM64)

# specify the cross compiler
IF(NOT DEFINED ENV{CC})
    SET(CMAKE_C_COMPILER aarch64-w64-mingw32-clang)
ENDIF()
IF(NOT DEFINED ENV{CXX})
    SET(CMAKE_CXX_COMPILER aarch64-w64-mingw32-clang++)
ENDIF()

# where is the target environment
SET(CMAKE_FIND_ROOT_PATH /usr/aarch64-w64-mingw32/sys-root/mingw)

# search for programs in the build host directories
SET(CMAKE_FIND_ROOT_PATH_MODE_PROGRAM NEVER)
# for libraries and headers in the target directories
SET(CMAKE_FIND_ROOT_PATH_MODE_LIBRARY ONLY)
SET(CMAKE_FIND_ROOT_PATH_MODE_INCLUDE ONLY)

# set the resource compiler (RHBZ #652435)
IF(NOT DEFINED ENV{RC})
    SET(CMAKE_RC_COMPILER aarch64-w64-mingw32-windres)
ENDIF()

# These are needed for compiling lapack (RHBZ #753906)
SET(CMAKE_AR aarch64-w64-mingw32-ar CACHE FILEPATH "Archiver")
SET(CMAKE_RANLIB aarch64-w64-mingw32-ranlib CACHE FILEPATH "Ranlib")

# Workaround failure to detect boost (see #2037724)
SET(Boost_ARCHITECTURE "-a64")
