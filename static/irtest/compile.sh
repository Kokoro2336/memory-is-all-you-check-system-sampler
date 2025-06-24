#/usr/bin/bash

# compile all the .c files to ir files

# if the arg is clean then remove all the .ll files
if [ "$1" == "clean" ]; then
    echo "Cleaning up .ll files..."
    rm -f *.ll
    exit 0
fi
for file in *.c; do
    if [ -f "$file" ]; then
        echo "Compiling $file to IR..."
        clang -S -emit-llvm -g "$file" -o "${file%.c}.ll"
        if [ $? -ne 0 ]; then
            echo "Error compiling $file"
            exit 1
        fi
    else
        echo "No .c files found in the current directory."
    fi
done