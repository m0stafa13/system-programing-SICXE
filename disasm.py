FORMAT1 = {
    0xC4: "FIX", 0xC0: "FLOAT", 0xF4: "HIO",
    0xC8: "NORM", 0xF0: "SIO", 0xF8: "TIO"
}

FORMAT2 = {
    0x90: "ADDR", 0xB4: "CLEAR", 0xA0: "COMPR", 0x9C: "DIVR",
    0x98: "MULR", 0xAC: "RMO", 0xA4: "SHIFTL", 0xA8: "SHIFTR",
    0x94: "SUBR", 0xB0: "SVC", 0xB8: "TIXR"
}

FORMAT34 = {
    0x00: "LDA", 0x04: "LDX", 0x08: "LDL", 0x0C: "STA", 0x10: "STX",
    0x14: "STL", 0x18: "ADD", 0x1C: "SUB", 0x20: "MUL", 0x24: "DIV",
    0x28: "COMP", 0x2C: "TIX", 0x30: "JEQ", 0x34: "JGT", 0x38: "JLT",
    0x3C: "J", 0x40: "AND", 0x44: "OR", 0x48: "JSUB", 0x4C: "RSUB",
    0x50: "LDCH", 0x54: "STCH", 0x58: "ADDF", 0x5C: "SUBF", 0x60: "MULF",
    0x64: "DIVF", 0x68: "LDB", 0x6C: "LDS", 0x70: "LDF", 0x74: "LDT",
    0x78: "STB", 0x7C: "STS", 0x80: "STF", 0x84: "STT", 0x88: "COMPF",
    0xD0: "LPS", 0xD4: "STI", 0xD8: "RD", 0xDC: "WD", 0xE0: "TD",
    0xE8: "STSW", 0xEC: "SSK"
}

REGISTERS = {0: "A", 1: "X", 2: "L", 3: "B", 4: "S", 5: "T", 6: "F", 8: "PC", 9: "SW"}
JUMPS = ["J", "JEQ", "JGT", "JLT", "JSUB"]

BYTE_INSTRUCTIONS = ["LDCH", "STCH", "RD", "WD", "TD"]


def read_records(path):
    records = []
    file = open(path, encoding="utf-8-sig")
    for line in file:
        line = line.strip().upper()
        if line == "":
            continue
        if "^" in line:
            parts = []
            for part in line.split("^"):
                parts.append(part.strip())
            if parts[0] == "T":
                object_code = "".join(parts[3:])
                parts = [parts[0], parts[1], parts[2], object_code]
        elif line[0] == "H":
            parts = ["H", line[1:7].strip(), line[7:13], line[13:19]]
        elif line[0] == "T" or line[0] == "M":
            parts = [line[0], line[1:7], line[7:9], line[9:]]
        else:
            parts = [line[0], line[1:]]
        records.append(parts)
    file.close()
    return records

# convert data to addressing
def load_memory(records):
    memory = {}
    for record in records:
        if record[0] == "T":
            address = int(record[1], 16)
            for byte in bytes.fromhex(record[3]):
                memory[address] = byte
                address = address + 1
    return memory
#text record to bytes
#*T^002000^03^052000B4  ==
# {
#     0x2000: 0x05,
#     0x2001: 0x20,
#     0x2002: 0x00,
#     0x2003: 0xB4
# }


def decode_format2(name, byte2):
    r1 = byte2 >> 4
    r2 = byte2 & 0x0F
    if name == "SVC":
        operand = str(r1)
    elif r1 not in REGISTERS:
        return None
    elif name == "CLEAR" or name == "TIXR":
        operand = REGISTERS[r1]
    elif name == "SHIFTL" or name == "SHIFTR":
        operand = REGISTERS[r1] + "," + str(r2 + 1)
    elif r2 in REGISTERS:
        operand = REGISTERS[r1] + "," + REGISTERS[r2]
    else:
        return None
    return {"name": name, "size": 2, "operand": operand}


def decode_format34(name, memory, pc):
    if pc + 2 not in memory:
        return None
    byte1 = memory[pc]
    byte2 = memory[pc + 1]
    byte3 = memory[pc + 2]
    ni = byte1 & 0x03
    x = (byte2 & 0x80) != 0
    b = (byte2 & 0x40) != 0
    p = (byte2 & 0x20) != 0
    e = (byte2 & 0x10) != 0
    instruction = {"name": name, "size": 3, "x": x, "prefix": ""}
    if ni == 0:
        if name == "RSUB":
            return {"name": name, "size": 3, "prefix": ""}
        instruction["target"] = (byte2 & 0x7F) * 256 + byte3
        return instruction
    if ni == 1:
        instruction["prefix"] = "#"
    elif ni == 2:
        instruction["prefix"] = "@"
    if b and p:
        return None
    if e and (b or p):
        return None
    value = (byte2 & 0x0F) * 256 + byte3
    if e:
        if pc + 3 not in memory:
            return None
        instruction["size"] = 4
        value = value * 256 + memory[pc + 3]
    if name == "RSUB":
        return {"name": name, "size": instruction["size"], "prefix": ""}
    if p:
        if value >= 2048:
            value = value - 4096
        instruction["target"] = pc + 3 + value
    elif b:
        instruction["disp"] = value
    elif ni == 1 and name != "LDB":
        instruction["operand"] = str(value)
    else:
        instruction["target"] = value
    return instruction


def decode(memory, pc):
    if pc not in memory:
        return None
    byte1 = memory[pc]
    if byte1 in FORMAT1:
        return {"name": FORMAT1[byte1], "size": 1}
    if byte1 in FORMAT2:
        if pc + 1 not in memory:
            return None
        return decode_format2(FORMAT2[byte1], memory[pc + 1])
    opcode = byte1 & 0xFC
    if opcode in FORMAT34:
        return decode_format34(FORMAT34[opcode], memory, pc)
    return None


def get_reference(instruction, labels):
    if "target" in instruction:
        target = instruction["target"]
        if target in labels:
            reference = labels[target]
        else:
            reference = format(target, "04X")
    elif "disp" in instruction:
        reference = "(B)+" + format(instruction["disp"], "03X")
    elif "operand" in instruction:
        reference = instruction["operand"]
    else:
        return ""
    if "prefix" in instruction:
        reference = instruction["prefix"] + reference
    if "x" in instruction and instruction["x"]:
        reference = reference + ",X"
    return reference


def find_end(pc, end, memory, instructions, labels):
    reserved = pc not in memory
    stop = pc + 1
    while stop < end:
        if stop in labels or stop in instructions:
            break
        if (stop not in memory) != reserved:
            break
        stop = stop + 1
    return stop


def is_text(data):
    has_letter = False
    for byte in data:
        if byte < 32 or byte > 126 or byte == ord("'"):
            return False
        if chr(byte).isalpha():
            has_letter = True
    return has_letter


def decode_data(pc, end, memory, instructions, labels, byte_addresses):
    size = find_end(pc, end, memory, instructions, labels) - pc
    if pc not in memory:
        if size % 3 == 0 and pc not in byte_addresses:
            return size, "RESW", str(size // 3)
        return size, "RESB", str(size)
    data = []
    for address in range(pc, pc + size):
        data.append(memory[address])
    if is_text(data):
        return size, "BYTE", "C'" + bytes(data).decode() + "'"
    if size > 3:
        size = 3
        data = data[0:3]
    if size == 3 and pc not in byte_addresses:
        number = int.from_bytes(bytes(data), "big", signed=True)
        return size, "WORD", str(number)
    return size, "BYTE", "X'" + bytes(data).hex().upper() + "'"


#* Check if the required memory addresses are not already used
def isFree(used, pc, size):
    for address in range(pc, pc + size):
        if address in used:
            return False
    return True

#* Find instructions and follow the program execution path using Base and Jumps.
def findInstructions(memory, entry, end):
    instructions = {}
    used = []
    toVisit = [entry]
    base = None
    while len(toVisit) > 0:
        pc = toVisit.pop()
        while pc not in used:
            instruction = decode(memory, pc)
            if instruction is None:
                break
            if not isFree(used, pc, instruction["size"]):
                break
            name = instruction["name"]
            if name == "LDB" and instruction["prefix"] == "#" and "target" in instruction:
                base = instruction["target"]
            #if it format 3
            if "disp" in instruction and base is not None:
                target = base + instruction["disp"]
                #*correcting calculate if it - 
                if target >= end and instruction["disp"] >= 2048:
                    target = target - 4096
                instruction["target"] = target
            instructions[pc] = instruction
            for address in range(pc, pc + instruction["size"]):
                used.append(address)
            if name in JUMPS and "target" in instruction and instruction["prefix"] != "@":
                toVisit.append(instruction["target"])
            if name == "J" or name == "RSUB":
                break
            pc = pc + instruction["size"]
#*base to calculate base relative in disassemble
    return instructions, base

#* function to make labels if found
def makeLabels(instructions, start, end, entry):
    labels = {}
    for instruction in instructions.values():
        if "target" in instruction:
            target = instruction["target"]
            if start <= target < end:
                #!04X => convert to hex in 0000
                labels[target] = "REF" + format(target, "04X")
    labels[entry] = "labelOne"
    return labels

#* Get and combine the object code from memory.
def getObjectCode(memory, pc, size):
    code = ""
# from memory read index contain from number(size) char in location pc and convert to hex
    for address in range(pc, pc + size):
        if address in memory:
            code = code + format(memory[address], "02X")
    return code

#!!main function to the program 

def disassemble():
    records = read_records("in.txt")
    header = records[0] #H in array
    programName = header[1] 
    start = int(header[2], 16)
    # end of program not length
    end = start + int(header[3], 16)
    entry = start
    for record in records:
        if record[0] == "E" and len(record) > 1 and record[1] != "":
            entry = int(record[1], 16)
    memory = load_memory(records)
    instructions, base = findInstructions(memory, entry, end)
    labels = makeLabels(instructions, start, end, entry)
    byteAddresses = []
    for instruction in instructions.values():
        if instruction["name"] in BYTE_INSTRUCTIONS and "target" in instruction:
            byteAddresses.append(instruction["target"])
    rows = [
        (format(start, "06X"), programName, "START", format(start, "06X"), "")
    ]
    pc = start
    while pc < end:
        #get this pc labels
        label = labels.get(pc, "")
        if pc in instructions:
            instruction = instructions[pc]
            size = instruction["size"]
            operation = instruction["name"]
            if size == 4:
                operation = "+" + operation
            reference = get_reference(instruction, labels)
        else:
            size, operation, reference = decode_data(
                pc, end, memory, instructions, labels, byteAddresses
            )
        objectCode = getObjectCode(memory, pc, size)
        rows.append((format(pc, "06X"), label, operation, reference, objectCode))
        if (operation == "LDB" or operation == "+LDB") and reference.startswith("#") and base is not None:
            rows.append(("", "", "BASE", reference[1:], ""))
        pc = pc + size
    rows.append((format(end, "06X"), "", "END", labels[entry], ""))
    symbols = []
    for address in sorted(labels):
        symbols.append((labels[address], format(address, "06X")))
    writeAssembly(rows)
    writeSymbolTable(symbols)


def writeAssembly(rows):
    text = "Location Counter | Label    | Instruction | Reference    | Object Code\n"
    for location, label, operation, reference, objectCode in rows:
        text += f"{location:<16} | {label:<8} | {operation:<11} | {reference:<12} | {objectCode}\n"
    file = open("assembly.txt", "w")
    file.write(text)
    file.close()
    print(text)


def writeSymbolTable(symbols):
    text = "Symbol   | Address\n"
    for name, address in symbols:
        text += f"{name:<8} | {address}\n"
    file = open("symbolTable.txt", "w")
    file.write(text)
    file.close()
    print(text)


disassemble()