## Project verification

**How to verify your project correctness:**
Verification checks that the simulator is implemented correctly (self-checks, deterministic cases, traces), and validation compares its outputs with the queueing formulas from the slides.

**Behaviours of the real system:**
Our system is an AI Accelerator chip, with main components Input DMA -> NPU Core <-> Inter-layer stage -> Output DMA. The chip is on a PCIe card and can be plugged into a host computer. Inference requests from several applications arrive at random times. Each one is copied to the card, then holds a slot in chip's SRAM (job slot), then it visits the NPU core (tensor engine, vector unit, special-function unit) and then goes to the inter-layer stage, which prepares the activations and weights of the next layer group and sends the request back to the NPU core. This back-and-forth repeats once for every layer group until the request goes to the output DMA. A request is rejected, dropped after a timeout, or refused when a resource it needs is full.

**Behaviours of the simulated system:**
The simulated system follows the same flow as a queueing network with Poisson arrivals, exponential service times, probabilistic routing (q, Delta), finite capacities (K_in, K_S, N) and a deadline drop. Specifically,
- The Input DMA has a queue with multiple servers (M/M/c/K_in), and the output DMA has a queue with 1 server (M/M/1)
- The NPU core has 3 computing components: Tensor engine (M/M/c), Vector unit (M/M/1), Special-function unit (M/M/1/K_S).
- The Inter-layer stage prepares the activations and weights between layers, this unit is always available for each job slot (M/M/infinity)
- The M/M/N/N queue model is represented by the job-slot (SRAM slot) mechanism, if the SRAM is full, then the job is loss.

Simulated time is moved only by the bkitevsim dispatcher.

**Indicators that prove the simulation runs correctly:**
Jobs with deterministic service take exactly the time given by the theoretical calculation.
Little's law holds at every node.
Every request has exactly one outcome.
Busy slots never exceed N job slots.
The simulated metrics are checked against the exact results.

**Work performed to measure correctness:**
We ran a single deterministic job, ran each station alone against its queueing formula, ran the whole accelerator as a Jackson network (unlimited queues, no deadline, unlimited slots), and repeated runs with different seeds and slightly different arrival rates.

**Expected outcome of the correctness measurement:**
The deterministic runs give the same time that we compute theoretically, and none of the indicators above ever fails. In the runs that have an exact queueing result, every simulated mean stays within 5% of the exact value.



## System parameters
"Describe 3 types of system parameters, each type give me the 2 most significant ones"

**1st constant:**
DMA setup time t_DMA = 0.1 ms, the fixed cost to start any transfer.

**2nd constant:**
Tensor-core throughput P_eff = 100 GOPS per core, which sets the tensor operation time (1.6 ms for the baseline network).

**1st parameter/argument:**
Arrival rate lambda = 0.2 requests/ms, given to each run as an input of the workload.

**2nd parameter/argument:**
Number of job slots N = 10, given to each run as a hardware configuration input.

**1st variable:**
Number of busy job slots. It changes during the run between 0 and N, and when it reaches N, new requests are lost.

**2nd variable:**
Queue length at the tensor engine. It changes as operations arrive and finish, and it determines the waiting time.

## System factors

**1st factor:**
Number of job slots N (the on-card memory partitions, each request holds one for its whole inference run).

**Primary metrics:**
No-slot probability P_block, mean number of busy slots N_busy and 95th-percentile system latency W95.
Reason: A request holds its slot from the end of its input transfer to the end of its output transfer, so N limits how many requests can be inside the NPU core at once. When all N slots are busy, a new request is lost, which sets P_block and N_busy. More slots admit more requests, but the computing units stay the same, so the requests wait longer and W95 rises.

**Operational range:**
1 to 16 slots (levels 1, 4, 10, 16).

**Current baseline:**
N = 10 slots.

**2nd factor:**
Number of tensor cores c_T (servers at the tensor engine, the computing unit with the highest demand in an inference).

**Primary metrics:**
Tensor utilisation rho_T, mean waiting time at the tensor engine W_q,T and mean end-to-end latency W_sys.
Reason: The tensor engine has the highest demand per job, so c_T sets how busy its servers are (rho_T) and how long an operation waits for a free core (W_q,T), which means it also affects W_sys.

**Operational range:**
1 to 3 cores (levels 1, 2, 3).

**Current baseline:**
c_T = 2 cores.

**3rd factor:**
Memory bandwidth B, the speed of the PCIe link between the host and the card in each direction. The input DMA engines share it, each engine gets B/c_in, so B sets the transfer time of every request. The designer controls it by choosing the PCIe generation and the number of lanes.

**Primary metrics:**
Input DMA utilisation rho_in, stale-drop probability P_drop and mean end-to-end latency W_sys.
Reason: The input transfer takes 0.1 ms + c_in x D_in / B, so a lower bandwidth makes every transfer longer. The input DMA gets busier (rho_in), real-time requests wait longer and are dropped more often after the deadline (P_drop), and every request spends more time in transfers (W_sys).

**Operational range:**
0.5 to 2 GB/s (levels 0.5, 1, 2).

**Current baseline:**
B = 1 GB/s.
