# farmer is a Python service (pyproject.toml) with one C++ part: the touch helper that runs on the phone.
# deploy.sh builds the target buddy-farmer and installs the component farmer for it, like a C++ service.
add_subdirectory(touch)
if(TARGET buddy-farmer-touch)
    add_custom_target(buddy-farmer DEPENDS buddy-farmer-touch)
endif()
