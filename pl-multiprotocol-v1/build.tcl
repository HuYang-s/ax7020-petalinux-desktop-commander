set root [file dirname [file normalize [info script]]]
create_project axi_control "$root/build_safe" -part xc7z020clg400-2 -force
set_param general.maxThreads 4
add_files -norecurse "$root/bus_engine.v"
add_files -norecurse "$root/peripheral_core.v"
add_files -fileset constrs_1 -norecurse "$root/pins.xdc"
update_compile_order -fileset sources_1
create_bd_design axi_control
source "$root/ps_config.tcl"
set ps $processing_system7_0
set_property -dict [list CONFIG.PCW_USE_M_AXI_GP0 {1} CONFIG.PCW_USE_S_AXI_HP0 {0} CONFIG.PCW_USE_S_AXI_HP1 {0} CONFIG.PCW_USE_S_AXI_HP2 {0} CONFIG.PCW_USE_S_AXI_HP3 {0} CONFIG.PCW_IRQ_F2P_INTR {0} CONFIG.PCW_EN_I2C0 {0} CONFIG.PCW_EN_I2C1 {0} CONFIG.PCW_EN_EMIO_I2C0 {0} CONFIG.PCW_EN_EMIO_I2C1 {0} CONFIG.PCW_FPGA_FCLK1_ENABLE {0} CONFIG.PCW_FPGA_FCLK2_ENABLE {0}] $ps
make_bd_intf_pins_external [get_bd_intf_pins $ps/DDR]
make_bd_intf_pins_external [get_bd_intf_pins $ps/FIXED_IO]
set rst [create_bd_cell -type ip -vlnv xilinx.com:ip:proc_sys_reset:5.0 rst]
set_property CONFIG.C_EXT_RESET_HIGH 0 $rst
set lock [create_bd_cell -type ip -vlnv xilinx.com:ip:xlconstant:1.1 lock]
set_property CONFIG.CONST_VAL 1 $lock
set ctl [create_bd_cell -type ip -vlnv xilinx.com:ip:axi_interconnect:2.1 ctl]
set_property -dict [list CONFIG.NUM_SI {1} CONFIG.NUM_MI {2}] $ctl
set cmd [create_bd_cell -type ip -vlnv xilinx.com:ip:axi_gpio:2.0 command]
set_property -dict [list CONFIG.C_IS_DUAL {1} CONFIG.C_GPIO_WIDTH {32} CONFIG.C_ALL_OUTPUTS {1} CONFIG.C_GPIO2_WIDTH {32} CONFIG.C_ALL_INPUTS_2 {1} CONFIG.C_DOUT_DEFAULT {0x00000000}] $cmd
set stat [create_bd_cell -type ip -vlnv xilinx.com:ip:axi_gpio:2.0 status]
set_property -dict [list CONFIG.C_IS_DUAL {1} CONFIG.C_GPIO_WIDTH {32} CONFIG.C_ALL_INPUTS {1} CONFIG.C_GPIO2_WIDTH {32} CONFIG.C_ALL_INPUTS_2 {1}] $stat
set probe [create_bd_cell -type module -reference peripheral_core probe]
proc intf {a b} {connect_bd_intf_net [get_bd_intf_pins $a] [get_bd_intf_pins $b]}
proc pin {a b} {connect_bd_net [get_bd_pins $a] [get_bd_pins $b]}
intf $ps/M_AXI_GP0 ctl/S00_AXI
intf ctl/M00_AXI command/S_AXI
intf ctl/M01_AXI status/S_AXI
pin $ps/FCLK_RESET0_N rst/ext_reset_in
pin lock/dout rst/dcm_locked
foreach x [list $ps/M_AXI_GP0_ACLK rst/slowest_sync_clk ctl/ACLK ctl/S00_ACLK ctl/M00_ACLK ctl/M01_ACLK command/s_axi_aclk status/s_axi_aclk probe/clk] {pin $ps/FCLK_CLK0 $x}
pin rst/interconnect_aresetn ctl/ARESETN
foreach x {ctl/S00_ARESETN ctl/M00_ARESETN ctl/M01_ARESETN command/s_axi_aresetn status/s_axi_aresetn probe/rstn} {pin rst/peripheral_aresetn $x}
pin command/gpio_io_o probe/command_i
pin probe/response_o command/gpio2_io_i
pin probe/id_o status/gpio_io_i
pin probe/count_o status/gpio2_io_i
foreach {n dir} {pin_input I pin_output O pin_enable O} {
 set port [create_bd_port -dir $dir -from 67 -to 0 $n]
 connect_bd_net [get_bd_pins probe/$n] $port
}
assign_bd_address -offset 0x41200000 -range 64K -target_address_space [get_bd_addr_spaces $ps/Data] [get_bd_addr_segs command/S_AXI/Reg] -force
assign_bd_address -offset 0x41210000 -range 64K -target_address_space [get_bd_addr_spaces $ps/Data] [get_bd_addr_segs status/S_AXI/Reg] -force
validate_bd_design
save_bd_design
write_bd_tcl -force "$root/recreate_bd.tcl"
generate_target all [get_files axi_control.bd]
add_files -norecurse [make_wrapper -files [get_files axi_control.bd] -top]
add_files -norecurse "$root/per2_top.v"
set_property top per2_top [current_fileset]
update_compile_order -fileset sources_1
launch_runs synth_1 -jobs 4
wait_on_run synth_1
if {![string match "*Complete*" [get_property STATUS [get_runs synth_1]]]} {error SYNTH_FAILED}
launch_runs impl_1 -to_step route_design -jobs 4
wait_on_run impl_1
if {![string match "*Complete*" [get_property STATUS [get_runs impl_1]]]} {error IMPL_FAILED}
open_run impl_1
report_utilization -file "$root/utilization.rpt"
report_timing_summary -report_unconstrained -file "$root/timing.rpt"
report_drc -file "$root/drc.rpt"
set wns [get_property SLACK [get_timing_paths -delay_type max -max_paths 1]]
set whs [get_property SLACK [get_timing_paths -delay_type min -max_paths 1]]
puts "AXI_CONTROL WNS=$wns WHS=$whs"
if {$wns<0 || $whs<0} {error TIMING_FAILED}
set buffers [get_cells -hier -filter {REF_NAME == IOBUF}]
puts "PER2_IOBUF_COUNT=[llength $buffers]"
if {[llength $buffers] != 68} {error IOBUF_COUNT_MISMATCH}
foreach c $buffers {
 set tp [get_pins "$c/T"]
 set net [get_nets -of_objects $tp]
 if {[llength $net] != 1} {error "IOBUF_T_NET_MISSING $c"}
 set sources [get_pins -of_objects $net -filter {DIRECTION == OUT}]
 if {[llength $sources] == 0} {error "IOBUF_T_SOURCE_MISSING $c"}
 foreach src $sources {
  set typ [get_property REF_NAME [get_cells -of_objects $src]]
  if {$typ eq "GND" || $typ eq "VCC"} {error "IOBUF_T_CONSTANT $c"}
 }
}
report_io -file "$root/io.rpt"
write_bitstream -force "$root/axi_control.bit"
write_hw_platform -fixed -force -file "$root/axi_control.xsa"
puts AXI_CONTROL_BUILD_PASS
exit
