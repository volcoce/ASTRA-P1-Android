! ASTRA validation harness; calls unmodified IERS reference routines.
program astra_subdaily_oracle
  implicit none
  real(kind=8) :: mjd, ocean(3), polar(2), dut, lod
  integer :: status
  do
    read (*, *, iostat=status) mjd
    if (status < 0) exit
    if (status /= 0) error stop "invalid MJD"
    call ORTHO_EOP(mjd, ocean)
    call PMSDNUT2(mjd, polar)
    call UTLIBR(mjd, dut, lod)
    write (*, '(F20.9,7(",",ES24.16E3))') mjd, ocean, polar, dut, lod
  end do
end program astra_subdaily_oracle
