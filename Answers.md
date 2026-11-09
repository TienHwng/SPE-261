## Project verification

**How to verify your project correctness:**
Verification checks that the simulator is implemented correctly (self-checks, deterministic cases, traces), and validation compares its outputs with the queueing formulas from the slides.

**Behaviours of the real system:**
Our system is an AI Accelerator chip, with main components: Input DMA -> NPU Core -> Output DMA. The chip is on a PCIe card and can be plugged into a host computer. Inference requests from several applications arrive at random times. Each one is copied to the card then holds a slot in SRAM (job slot), then it visits the tensor, vector and special-function units for multiple layers until it finishes the inference. A request is rejected, timeout dropped, or refused when a resource it needs is full.

**Behaviours of the simulated system:**
The simulated system follows the same flow as a queueing network with Poisson arrivals, exponential service times, probabilistic routing (q, Δ), finite capacities (K_in, K_S, N) and a deadline drop. For specific:
- The Input DMA has a queue with 2 servers (2 DMA engine); output DMA has a queue with 1 server.
- The NPU core has 3 computing units (Tensor unit, Vector unit, Special functional unit), each unit is mapped to a Queue model.

Simulated time is moved only by the bkitevsim dispatcher.

**Indicators that prove the simulation runs correctly:**
Jobs with deterministic service takes time to finish as theoretical calculation. 
Little's law is correct at every node. 
Every request has exactly one outcome. 
Busy slots never exceed N job slot.
The simulated metrics are checked against the exact results.

**Work performed to measure correctness:**
We ran a single deterministic job, ran each station alone against its queueing formula, ran the whole accelerator as a Jackson network (unlimited queues, no deadline, unlimited slots), and repeated runs with different seeds and slightly different arrival rates.

**Expected outcome of the correctness measurement:**
The deterministic runs gives the same time that we compute theoretically, and none of the indicators above ever fails. In the runs that have an exact queueing result, every simulated mean stays within 5% of the exact value.

## System parameters
"Describe 3 types of system parameters, each type give me the 2 most significant ones"

**1st constant:**
DMA setup time τ_DMA = 0.1 ms, the fixed cost to start any transfer.

**2nd constant:**
Tensor-core throughput P_eff = 100 GOPS per core, which sets the tensor operation time (1.6 ms for the baseline network).

**1st parameter/argument:**
Arrival rate λ = 0.2 requests/ms, given to each run as an input of the workload.

**2nd parameter/argument:**
Number of job slots N = 10, given to each run as a hardware configuration input.

**1st variable:**
Number of busy job slots. It changes during the run between 0 and N, and when it reaches N, new requests are lost.

**2nd variable:**
Queue length at the tensor engine. It changes as operations arrive and finish, and it determines the waiting time.

## Study factors

**1st factor:**
Number of job slots N (the on-card memory partitions, each request holds one for its whole inference run).

**Primary metrics:**
No-slot probability P_block, mean number of busy slots N_busy and 95th-percentile system latency W95. 
Reason: A request holds its slot from the end of its input transfer to the end of its output transfer, so N limits how many requests can be inside the NPU core at once. When all N slots are busy, a new request is lost, which sets P_block and N_busy. More slots admit more requests, but computing units remain, so W95 rises.

**Operational range:**
1 to 16 slots (levels 1, 4, 10, 16).

**Current baseline:**
N = 10 slots.

**2nd factor:**
Number of tensor cores c_T (servers at the tensor engine - the computing unit with the highest demand in an inference).

**Primary metrics:**
Tensor utilisation ρ_T, mean waiting time at the tensor engine W_q,T and mean end-to-end latency W_sys. The tensor engine has the highest demand per job, so c_T sets how busy its servers are (ρ_T) and how long an operation waits for a free core (W_{q,T}), which means it also affects W_sys.

**Operational range:**
1 to 3 cores (levels 1, 2, 3). At λ = 0.2 /ms the offered tensor load is ρ_T = λ·V_T·S_T/c_T = 0.2·4.69·1.6/c_T = 1.50, 0.75 and 0.50, so one core is overloaded.

**Current baseline:**
c_T = 2 cores.

**3rd factor:**
Network depth, the mean number of layer groups of an inference. The network depth can be controlled when the host computer only want to run a specific model.

**Primary metrics:**
Mean end-to-end latency W_sys, no-slot probability P_block and visits per job V_i.
Reason: The depth multiplies the visits V_i of a job to every unit, so a deeper network keeps its job slot longer, which raises P_block, and it waits and is served more often, which raises W_sys.

**Operational range:**
δ_back = 0.5, 0.75 and 0.875 (on average 2, 4 and 8 layer groups).

**Current baseline:**
δ_back = 0.75 (4 layer groups on average).
