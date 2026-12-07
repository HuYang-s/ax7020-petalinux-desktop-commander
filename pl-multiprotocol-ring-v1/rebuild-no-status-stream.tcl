set root [file dirname [file normalize [info script]]]
open_project "$root/build_safe/axi_control.xpr"
set_param general.maxThreads 4
open_bd_design [get_files axi_control.bd]
set_property CONFIG.c_sg_include_stscntrl_strm 0 [get_bd_cells dma]
validate_bd_design
save_bd_design
write_bd_tcl -force "$root/recreate_bd.tcl"
generate_target all [get_files axi_control.bd]
update_compile_order -fileset sources_1
reset_run impl_1
reset_run synth_1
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
set input_only [get_cells -hier -filter {REF_NAME == IBUF}]
puts "MUT5_IOBUF_COUNT=[llength $buffers]"
if {[llength $buffers] != 67} {error IOBUF_COUNT_MISMATCH}
set reserved [get_cells -hier -filter {REF_NAME == IBUF && NAME =~ *guard_input*}]
if {[llength $reserved] != 1} {error GUARD_INPUT_MISMATCH}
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
