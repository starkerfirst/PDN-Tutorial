// ============================================================================
// Cadence Xcelium Bit-Accurate Verification Testbench for `ape_iir_cal.v`
// Streams real Xcelium `xpp_78td` predicted currents + simulated window
// comparator events through `ape_iir_cal.v`, verifying both the Q14 IIR
// datapath and the event-driven Co/Rc calibration classification FSM!
// ============================================================================
`timescale 1ns/1ps

module tb_ape_verify;
    reg                clk = 0;
    reg                rst_n = 0;
    reg  [15:0]        i_core_q12 = 0;
    reg                coeff_we = 0;
    reg  signed [17:0] b0_q14_in = 0, b1_q14_in = 0, b2_q14_in = 0;
    reg  signed [17:0] a1_q14_in = 0, a2_q14_in = 0;
    reg                ov_flag = 0, uv_flag = 0, fast_slope = 0;
    wire [15:0]        i_load_q12;
    wire               cal_trig;
    wire [1:0]         cal_mode;
    wire [31:0]        q_integ_out;

    always #5 clk = ~clk; // 100 MHz

    ape_iir_cal dut (
        .clk         (clk),
        .rst_n       (rst_n),
        .i_core_q12  (i_core_q12),
        .coeff_we    (coeff_we),
        .b0_q14_in   (b0_q14_in),
        .b1_q14_in   (b1_q14_in),
        .b2_q14_in   (b2_q14_in),
        .a1_q14_in   (a1_q14_in),
        .a2_q14_in   (a2_q14_in),
        .ov_flag     (ov_flag),
        .uv_flag     (uv_flag),
        .fast_slope  (fast_slope),
        .i_load_q12  (i_load_q12),
        .cal_trig    (cal_trig),
        .cal_mode    (cal_mode),
        .q_integ_out (q_integ_out)
    );

    integer fc, fi, fo, rc, cyc;
    integer b0_i, b1_i, b2_i, a1_i, a2_i;
    integer ic_v, ov_v, uv_v, fs_v;

    initial begin
        fc = $fopen("ape_coeffs_q14.txt", "r");
        rc = $fscanf(fc, "%d %d %d %d %d\n", b0_i, b1_i, b2_i, a1_i, a2_i);
        $fclose(fc);

        fi = $fopen("ape_stim.txt", "r");
        fo = $fopen("ape_hw_out.csv", "w");
        $fwrite(fo, "cycle,i_load_q12,cal_trig,cal_mode,q_integ\n");

        rst_n = 0;
        repeat (2) @(posedge clk);
        rst_n = 1;

        // Load Q2.14 IIR coefficients
        coeff_we  = 1'b1;
        b0_q14_in = b0_i[17:0];
        b1_q14_in = b1_i[17:0];
        b2_q14_in = b2_i[17:0];
        a1_q14_in = a1_i[17:0];
        a2_q14_in = a2_i[17:0];
        @(posedge clk);
        coeff_we  = 1'b0;

        cyc = 0;
        while (!$feof(fi)) begin
            rc = $fscanf(fi, "%d %d %d %d\n", ic_v, ov_v, uv_v, fs_v);
            if (rc == 4) begin
                i_core_q12 = ic_v[15:0];
                ov_flag    = ov_v[0];
                uv_flag    = uv_v[0];
                fast_slope = fs_v[0];
                @(posedge clk);
                #1;
                $fwrite(fo, "%0d,%0d,%0d,%0d,%0d\n", cyc, i_load_q12, cal_trig, cal_mode, q_integ_out);
                cyc = cyc + 1;
            end
        end

        $fclose(fi);
        $fclose(fo);
        $display("XCELIUM_APE_VERIFY_DONE cycles=%0d", cyc);
        $finish;
    end
endmodule
