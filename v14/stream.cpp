// Process many distinct post-signature Tapscripts without a file per leaf.
// Retain the same opcode implementation and flags as the v12 replay reader.
#define SAT0SHI_V14_SCORES
#include "../regtest/core_subset.cpp"
int main() {
    std::ios::sync_with_stdio(false);
    std::cin.tie(nullptr);
    const unsigned flags=SCRIPT_VERIFY_MINIMALDATA | SCRIPT_VERIFY_DISCOURAGE_OP_SUCCESS;
    uint32_t n;
    while(std::cin.read(reinterpret_cast<char*>(&n),4)) {
        int size=std::cin.get();
        if(size<1 || size>96 || !n || n>400000) return 2;
        std::vector<valtype> stack(2);
        for(int k=0;k<size;k++){
            int ch=std::cin.get();
            if(ch<32 || ch>126) return 3;
            stack.push_back(valtype{static_cast<unsigned char>(ch)});
        }
        CScript code;
        code.resize(n);
        if(!std::cin.read(reinterpret_cast<char*>(code.data()),n)) return 4;
        ScriptExecutionData data{};
        ScriptError err{};
        if(!ExecuteWitnessScript(stack,code,flags,SigVersion::TAPSCRIPT,BaseSignatureChecker{},data,&err)){
            std::cerr<<"rejected "<<int(err)<<std::endl;
            return 5;
        }
    }
    return std::cin.eof()?0:6;
}
