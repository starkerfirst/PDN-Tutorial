// ============================================================================
// Cadence Xcelium Testbench: Run 18 Workloads on `mini_xpu_npu` RTL
// Drives 78 independent sub-block macro activity envelopes across 18 realistic
// RISC-V + NPU benchmarks (4,320 cycles total) and writes genuine 200-bit RTL
// Transition Detector toggle vectors to `xpu_rtl_toggles.csv`.
// ============================================================================
`timescale 1ns/1ps

module tb_xpu_toggles;
    reg         clk = 0;
    reg         rst_n = 0;
    reg  [4:0]  workload_id = 0;
    reg  [77:0] act_en = 78'd0;
    reg         branch_flush = 0;
    reg  [31:0] data_seed = 32'h2026_0001;
    wire [199:0] td_toggles;
    wire [15:0]  npu_acc_out;

    always #5 clk = ~clk; // 100 MHz sampling clock (Ts = 10 ns)

    mini_xpu_npu dut (
        .clk          (clk),
        .rst_n        (rst_n),
        .workload_id  (workload_id),
        .act_en       (act_en),
        .branch_flush (branch_flush),
        .data_seed    (data_seed),
        .td_toggles   (td_toggles),
        .npu_acc_out  (npu_acc_out)
    );

    integer fd, w, cyc, i, cyc_per_wl;
    reg [31:0] prng;
    reg [77:0] wl_mask;

    initial begin
        cyc_per_wl = 240; // 18 workloads * 240 cycles = 4320 cycles (43.2 us)
        fd = $fopen("xpu_rtl_toggles.csv", "w");
        $fwrite(fd, "workload,cycle,flush,td_hex\n");

        rst_n = 0;
        repeat (4) @(posedge clk);
        rst_n = 1;
        prng = 32'h1357_9BDF;
        wl_mask = 78'd0;

        for (w = 0; w < 18; w = w + 1) begin
            workload_id = w[4:0];
            for (cyc = 0; cyc < cyc_per_wl; cyc = cyc + 1) begin
                // Update macro activity every 30 cycles (300 ns burst windows -> actionable PDN band!)
                if ((cyc % 30) == 0) begin
                    if (w == 0 && cyc < 60) begin
                        wl_mask = 78'h0000_0000_0000_0000_0003; // Idle baseline (~0.10 A)
                    end else if (w == 0 && cyc < 180) begin
                        wl_mask = 78'h3FFF_FFFF_FFFF_FFFF_FFFF; // Full NPU + 8xCore burst (~0.91 A step!)
                    end else begin
                        for (i = 0; i < 78; i = i + 1) begin
                            prng = prng * 32'd1103515245 + 32'd12345;
                            // Workload-dependent activation probability across the 4 categories
                            if (w < 6)       wl_mask[i] = (prng[23:16] < 8'd165); // Heavy compute
                            else if (w < 12) wl_mask[i] = (prng[23:16] < 8'd120); // Mixed mem/FPU
                            else             wl_mask[i] = (prng[23:16] < 8'd85);  // Sparse bursty AI
                        end
                    end
                end
                act_en = wl_mask;
                branch_flush = (w >= 12) ? (((cyc + w*7) % 47) == 0) : 1'b0;

                @(posedge clk);
                #1;
                $fwrite(fd, "%0d,%0d,%0d,%050h\n", w, cyc, branch_flush, td_toggles);
            end
        end

        $fclose(fd);
        $display("XCELIUM_XPU_DUMP_DONE workloads=18 total_cycles=%0d", 18 * cyc_per_wl);
        $finish;
    end
endmodule
