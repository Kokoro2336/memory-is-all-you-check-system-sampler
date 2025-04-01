; ModuleID = 'test/HeapOverFlow.c'
source_filename = "test/HeapOverFlow.c"
target datalayout = "e-m:e-p270:32:32-p271:32:32-p272:64:64-i64:64-i128:128-f80:128-n8:16:32:64-S128"
target triple = "x86_64-unknown-linux-gnu"

@testList = dso_local global [4 x ptr] [ptr @test0, ptr @test1, ptr @test2, ptr @test3], align 16, !dbg !0
@.str = private unnamed_addr constant [10 x i8] c"test %ld\0A\00", align 1, !dbg !9

; Function Attrs: noinline nounwind optnone uwtable
define dso_local void @test0() #0 !dbg !29 {
  %1 = alloca ptr, align 8
    #dbg_declare(ptr %1, !33, !DIExpression(), !34)
  %2 = call noalias ptr @malloc(i64 noundef 8) #4, !dbg !35
  store ptr %2, ptr %1, align 8, !dbg !34
  %3 = load ptr, ptr %1, align 8, !dbg !36
  %4 = getelementptr inbounds i32, ptr %3, i64 1, !dbg !36
  store i32 1, ptr %4, align 4, !dbg !37
  %5 = load ptr, ptr %1, align 8, !dbg !38
  call void @free(ptr noundef %5) #5, !dbg !39
  ret void, !dbg !40
}

; Function Attrs: nounwind allocsize(0)
declare noalias ptr @malloc(i64 noundef) #1

; Function Attrs: nounwind
declare void @free(ptr noundef) #2

; Function Attrs: noinline nounwind optnone uwtable
define dso_local void @test1() #0 !dbg !41 {
  %1 = alloca ptr, align 8
    #dbg_declare(ptr %1, !42, !DIExpression(), !43)
  %2 = call noalias ptr @malloc(i64 noundef 8) #4, !dbg !44
  store ptr %2, ptr %1, align 8, !dbg !43
  %3 = load ptr, ptr %1, align 8, !dbg !45
  %4 = getelementptr inbounds i32, ptr %3, i64 2, !dbg !45
  store i32 1, ptr %4, align 4, !dbg !46
  %5 = load ptr, ptr %1, align 8, !dbg !47
  call void @free(ptr noundef %5) #5, !dbg !48
  ret void, !dbg !49
}

; Function Attrs: noinline nounwind optnone uwtable
define dso_local void @test2() #0 !dbg !50 {
  %1 = alloca [2 x [2 x i32]], align 16
    #dbg_declare(ptr %1, !51, !DIExpression(), !55)
  %2 = getelementptr inbounds [2 x [2 x i32]], ptr %1, i64 0, i64 1, !dbg !56
  %3 = getelementptr inbounds [2 x i32], ptr %2, i64 0, i64 1, !dbg !56
  store i32 1, ptr %3, align 4, !dbg !57
  %4 = getelementptr inbounds [2 x [2 x i32]], ptr %1, i64 0, i64 2, !dbg !58
  %5 = getelementptr inbounds [2 x i32], ptr %4, i64 0, i64 2, !dbg !58
  store i32 1, ptr %5, align 8, !dbg !59
  ret void, !dbg !60
}

; Function Attrs: noinline nounwind optnone uwtable
define dso_local void @test3() #0 !dbg !61 {
  %1 = alloca ptr, align 8
  %2 = alloca i32, align 4
  %3 = alloca i32, align 4
    #dbg_declare(ptr %1, !62, !DIExpression(), !63)
  %4 = call noalias ptr @malloc(i64 noundef 16) #4, !dbg !64
  store ptr %4, ptr %1, align 8, !dbg !63
    #dbg_declare(ptr %2, !65, !DIExpression(), !67)
  store i32 0, ptr %2, align 4, !dbg !67
  br label %5, !dbg !68

5:                                                ; preds = %14, %0
  %6 = load i32, ptr %2, align 4, !dbg !69
  %7 = icmp slt i32 %6, 2, !dbg !71
  br i1 %7, label %8, label %17, !dbg !72

8:                                                ; preds = %5
  %9 = call noalias ptr @malloc(i64 noundef 8) #4, !dbg !73
  %10 = load ptr, ptr %1, align 8, !dbg !75
  %11 = load i32, ptr %2, align 4, !dbg !76
  %12 = sext i32 %11 to i64, !dbg !75
  %13 = getelementptr inbounds ptr, ptr %10, i64 %12, !dbg !75
  store ptr %9, ptr %13, align 8, !dbg !77
  br label %14, !dbg !78

14:                                               ; preds = %8
  %15 = load i32, ptr %2, align 4, !dbg !79
  %16 = add nsw i32 %15, 1, !dbg !79
  store i32 %16, ptr %2, align 4, !dbg !79
  br label %5, !dbg !80, !llvm.loop !81

17:                                               ; preds = %5
  %18 = load ptr, ptr %1, align 8, !dbg !84
  %19 = getelementptr inbounds ptr, ptr %18, i64 1, !dbg !84
  %20 = load ptr, ptr %19, align 8, !dbg !84
  %21 = getelementptr inbounds i32, ptr %20, i64 1, !dbg !84
  store i32 1, ptr %21, align 4, !dbg !85
  %22 = load ptr, ptr %1, align 8, !dbg !86
  %23 = getelementptr inbounds ptr, ptr %22, i64 2, !dbg !86
  %24 = load ptr, ptr %23, align 8, !dbg !86
  %25 = getelementptr inbounds i32, ptr %24, i64 2, !dbg !86
  store i32 1, ptr %25, align 4, !dbg !87
    #dbg_declare(ptr %3, !88, !DIExpression(), !90)
  store i32 0, ptr %3, align 4, !dbg !90
  br label %26, !dbg !91

26:                                               ; preds = %35, %17
  %27 = load i32, ptr %3, align 4, !dbg !92
  %28 = icmp slt i32 %27, 2, !dbg !94
  br i1 %28, label %29, label %38, !dbg !95

29:                                               ; preds = %26
  %30 = load ptr, ptr %1, align 8, !dbg !96
  %31 = load i32, ptr %3, align 4, !dbg !98
  %32 = sext i32 %31 to i64, !dbg !96
  %33 = getelementptr inbounds ptr, ptr %30, i64 %32, !dbg !96
  %34 = load ptr, ptr %33, align 8, !dbg !96
  call void @free(ptr noundef %34) #5, !dbg !99
  br label %35, !dbg !100

35:                                               ; preds = %29
  %36 = load i32, ptr %3, align 4, !dbg !101
  %37 = add nsw i32 %36, 1, !dbg !101
  store i32 %37, ptr %3, align 4, !dbg !101
  br label %26, !dbg !102, !llvm.loop !103

38:                                               ; preds = %26
  %39 = load ptr, ptr %1, align 8, !dbg !105
  call void @free(ptr noundef %39) #5, !dbg !106
  ret void, !dbg !107
}

; Function Attrs: noinline nounwind optnone uwtable
define dso_local i32 @main() #0 !dbg !108 {
  %1 = alloca i32, align 4
  %2 = alloca i64, align 8
  store i32 0, ptr %1, align 4
    #dbg_declare(ptr %2, !111, !DIExpression(), !114)
  store i64 0, ptr %2, align 8, !dbg !114
  br label %3, !dbg !115

3:                                                ; preds = %12, %0
  %4 = load i64, ptr %2, align 8, !dbg !116
  %5 = icmp ult i64 %4, 4, !dbg !118
  br i1 %5, label %6, label %15, !dbg !119

6:                                                ; preds = %3
  %7 = load i64, ptr %2, align 8, !dbg !120
  %8 = call i32 (ptr, ...) @printf(ptr noundef @.str, i64 noundef %7), !dbg !122
  %9 = load i64, ptr %2, align 8, !dbg !123
  %10 = getelementptr inbounds nuw [4 x ptr], ptr @testList, i64 0, i64 %9, !dbg !124
  %11 = load ptr, ptr %10, align 8, !dbg !124
  call void (...) %11(), !dbg !124
  br label %12, !dbg !125

12:                                               ; preds = %6
  %13 = load i64, ptr %2, align 8, !dbg !126
  %14 = add i64 %13, 1, !dbg !126
  store i64 %14, ptr %2, align 8, !dbg !126
  br label %3, !dbg !127, !llvm.loop !128

15:                                               ; preds = %3
  ret i32 0, !dbg !130
}

declare i32 @printf(ptr noundef, ...) #3

attributes #0 = { noinline nounwind optnone uwtable "frame-pointer"="all" "min-legal-vector-width"="0" "no-trapping-math"="true" "stack-protector-buffer-size"="8" "target-cpu"="x86-64" "target-features"="+cmov,+cx8,+fxsr,+mmx,+sse,+sse2,+x87" "tune-cpu"="generic" }
attributes #1 = { nounwind allocsize(0) "frame-pointer"="all" "no-trapping-math"="true" "stack-protector-buffer-size"="8" "target-cpu"="x86-64" "target-features"="+cmov,+cx8,+fxsr,+mmx,+sse,+sse2,+x87" "tune-cpu"="generic" }
attributes #2 = { nounwind "frame-pointer"="all" "no-trapping-math"="true" "stack-protector-buffer-size"="8" "target-cpu"="x86-64" "target-features"="+cmov,+cx8,+fxsr,+mmx,+sse,+sse2,+x87" "tune-cpu"="generic" }
attributes #3 = { "frame-pointer"="all" "no-trapping-math"="true" "stack-protector-buffer-size"="8" "target-cpu"="x86-64" "target-features"="+cmov,+cx8,+fxsr,+mmx,+sse,+sse2,+x87" "tune-cpu"="generic" }
attributes #4 = { nounwind allocsize(0) }
attributes #5 = { nounwind }

!llvm.dbg.cu = !{!2}
!llvm.module.flags = !{!21, !22, !23, !24, !25, !26, !27}
!llvm.ident = !{!28}

!0 = !DIGlobalVariableExpression(var: !1, expr: !DIExpression())
!1 = distinct !DIGlobalVariable(name: "testList", scope: !2, file: !3, line: 40, type: !15, isLocal: false, isDefinition: true)
!2 = distinct !DICompileUnit(language: DW_LANG_C11, file: !3, producer: "clang version 21.0.0git (https://github.com/llvm/llvm-project.git 8122bb9dbe39a1dde77eb4aad76bf1c0e70b2d89)", isOptimized: false, runtimeVersion: 0, emissionKind: FullDebug, retainedTypes: !4, globals: !8, splitDebugInlining: false, nameTableKind: None)
!3 = !DIFile(filename: "test/HeapOverFlow.c", directory: "/home/qiuy/OS-project248", checksumkind: CSK_MD5, checksum: "2d4dbdbe2aeb35323a1b4dbf4dd2aa4a")
!4 = !{!5, !7}
!5 = !DIDerivedType(tag: DW_TAG_pointer_type, baseType: !6, size: 64)
!6 = !DIBasicType(name: "int", size: 32, encoding: DW_ATE_signed)
!7 = !DIDerivedType(tag: DW_TAG_pointer_type, baseType: !5, size: 64)
!8 = !{!0, !9}
!9 = !DIGlobalVariableExpression(var: !10, expr: !DIExpression())
!10 = distinct !DIGlobalVariable(scope: null, file: !3, line: 44, type: !11, isLocal: true, isDefinition: true)
!11 = !DICompositeType(tag: DW_TAG_array_type, baseType: !12, size: 80, elements: !13)
!12 = !DIBasicType(name: "char", size: 8, encoding: DW_ATE_signed_char)
!13 = !{!14}
!14 = !DISubrange(count: 10)
!15 = !DICompositeType(tag: DW_TAG_array_type, baseType: !16, size: 256, elements: !19)
!16 = !DIDerivedType(tag: DW_TAG_pointer_type, baseType: !17, size: 64)
!17 = !DISubroutineType(types: !18)
!18 = !{null, null}
!19 = !{!20}
!20 = !DISubrange(count: 4)
!21 = !{i32 7, !"Dwarf Version", i32 5}
!22 = !{i32 2, !"Debug Info Version", i32 3}
!23 = !{i32 1, !"wchar_size", i32 4}
!24 = !{i32 8, !"PIC Level", i32 2}
!25 = !{i32 7, !"PIE Level", i32 2}
!26 = !{i32 7, !"uwtable", i32 2}
!27 = !{i32 7, !"frame-pointer", i32 2}
!28 = !{!"clang version 21.0.0git (https://github.com/llvm/llvm-project.git 8122bb9dbe39a1dde77eb4aad76bf1c0e70b2d89)"}
!29 = distinct !DISubprogram(name: "test0", scope: !3, file: !3, line: 4, type: !30, scopeLine: 4, spFlags: DISPFlagDefinition, unit: !2, retainedNodes: !32)
!30 = !DISubroutineType(types: !31)
!31 = !{null}
!32 = !{}
!33 = !DILocalVariable(name: "x", scope: !29, file: !3, line: 5, type: !5)
!34 = !DILocation(line: 5, column: 8, scope: !29)
!35 = !DILocation(line: 5, column: 19, scope: !29)
!36 = !DILocation(line: 6, column: 3, scope: !29)
!37 = !DILocation(line: 6, column: 8, scope: !29)
!38 = !DILocation(line: 7, column: 8, scope: !29)
!39 = !DILocation(line: 7, column: 3, scope: !29)
!40 = !DILocation(line: 8, column: 1, scope: !29)
!41 = distinct !DISubprogram(name: "test1", scope: !3, file: !3, line: 10, type: !30, scopeLine: 10, spFlags: DISPFlagDefinition, unit: !2, retainedNodes: !32)
!42 = !DILocalVariable(name: "x", scope: !41, file: !3, line: 11, type: !5)
!43 = !DILocation(line: 11, column: 8, scope: !41)
!44 = !DILocation(line: 11, column: 19, scope: !41)
!45 = !DILocation(line: 13, column: 3, scope: !41)
!46 = !DILocation(line: 13, column: 8, scope: !41)
!47 = !DILocation(line: 14, column: 8, scope: !41)
!48 = !DILocation(line: 14, column: 3, scope: !41)
!49 = !DILocation(line: 15, column: 1, scope: !41)
!50 = distinct !DISubprogram(name: "test2", scope: !3, file: !3, line: 17, type: !30, scopeLine: 17, spFlags: DISPFlagDefinition, unit: !2, retainedNodes: !32)
!51 = !DILocalVariable(name: "x", scope: !50, file: !3, line: 19, type: !52)
!52 = !DICompositeType(tag: DW_TAG_array_type, baseType: !6, size: 128, elements: !53)
!53 = !{!54, !54}
!54 = !DISubrange(count: 2)
!55 = !DILocation(line: 19, column: 7, scope: !50)
!56 = !DILocation(line: 20, column: 3, scope: !50)
!57 = !DILocation(line: 20, column: 11, scope: !50)
!58 = !DILocation(line: 22, column: 3, scope: !50)
!59 = !DILocation(line: 22, column: 11, scope: !50)
!60 = !DILocation(line: 23, column: 1, scope: !50)
!61 = distinct !DISubprogram(name: "test3", scope: !3, file: !3, line: 25, type: !30, scopeLine: 25, spFlags: DISPFlagDefinition, unit: !2, retainedNodes: !32)
!62 = !DILocalVariable(name: "x", scope: !61, file: !3, line: 27, type: !7)
!63 = !DILocation(line: 27, column: 9, scope: !61)
!64 = !DILocation(line: 27, column: 21, scope: !61)
!65 = !DILocalVariable(name: "i", scope: !66, file: !3, line: 28, type: !6)
!66 = distinct !DILexicalBlock(scope: !61, file: !3, line: 28, column: 3)
!67 = !DILocation(line: 28, column: 12, scope: !66)
!68 = !DILocation(line: 28, column: 8, scope: !66)
!69 = !DILocation(line: 28, column: 19, scope: !70)
!70 = distinct !DILexicalBlock(scope: !66, file: !3, line: 28, column: 3)
!71 = !DILocation(line: 28, column: 21, scope: !70)
!72 = !DILocation(line: 28, column: 3, scope: !66)
!73 = !DILocation(line: 29, column: 19, scope: !74)
!74 = distinct !DILexicalBlock(scope: !70, file: !3, line: 28, column: 31)
!75 = !DILocation(line: 29, column: 5, scope: !74)
!76 = !DILocation(line: 29, column: 7, scope: !74)
!77 = !DILocation(line: 29, column: 10, scope: !74)
!78 = !DILocation(line: 30, column: 3, scope: !74)
!79 = !DILocation(line: 28, column: 27, scope: !70)
!80 = !DILocation(line: 28, column: 3, scope: !70)
!81 = distinct !{!81, !72, !82, !83}
!82 = !DILocation(line: 30, column: 3, scope: !66)
!83 = !{!"llvm.loop.mustprogress"}
!84 = !DILocation(line: 31, column: 3, scope: !61)
!85 = !DILocation(line: 31, column: 11, scope: !61)
!86 = !DILocation(line: 33, column: 3, scope: !61)
!87 = !DILocation(line: 33, column: 11, scope: !61)
!88 = !DILocalVariable(name: "i", scope: !89, file: !3, line: 34, type: !6)
!89 = distinct !DILexicalBlock(scope: !61, file: !3, line: 34, column: 3)
!90 = !DILocation(line: 34, column: 12, scope: !89)
!91 = !DILocation(line: 34, column: 8, scope: !89)
!92 = !DILocation(line: 34, column: 19, scope: !93)
!93 = distinct !DILexicalBlock(scope: !89, file: !3, line: 34, column: 3)
!94 = !DILocation(line: 34, column: 21, scope: !93)
!95 = !DILocation(line: 34, column: 3, scope: !89)
!96 = !DILocation(line: 35, column: 10, scope: !97)
!97 = distinct !DILexicalBlock(scope: !93, file: !3, line: 34, column: 31)
!98 = !DILocation(line: 35, column: 12, scope: !97)
!99 = !DILocation(line: 35, column: 5, scope: !97)
!100 = !DILocation(line: 36, column: 3, scope: !97)
!101 = !DILocation(line: 34, column: 27, scope: !93)
!102 = !DILocation(line: 34, column: 3, scope: !93)
!103 = distinct !{!103, !95, !104, !83}
!104 = !DILocation(line: 36, column: 3, scope: !89)
!105 = !DILocation(line: 37, column: 8, scope: !61)
!106 = !DILocation(line: 37, column: 3, scope: !61)
!107 = !DILocation(line: 38, column: 1, scope: !61)
!108 = distinct !DISubprogram(name: "main", scope: !3, file: !3, line: 42, type: !109, scopeLine: 42, spFlags: DISPFlagDefinition, unit: !2, retainedNodes: !32)
!109 = !DISubroutineType(types: !110)
!110 = !{!6}
!111 = !DILocalVariable(name: "i", scope: !112, file: !3, line: 43, type: !113)
!112 = distinct !DILexicalBlock(scope: !108, file: !3, line: 43, column: 3)
!113 = !DIBasicType(name: "unsigned long", size: 64, encoding: DW_ATE_unsigned)
!114 = !DILocation(line: 43, column: 22, scope: !112)
!115 = !DILocation(line: 43, column: 8, scope: !112)
!116 = !DILocation(line: 43, column: 29, scope: !117)
!117 = distinct !DILexicalBlock(scope: !112, file: !3, line: 43, column: 3)
!118 = !DILocation(line: 43, column: 31, scope: !117)
!119 = !DILocation(line: 43, column: 3, scope: !112)
!120 = !DILocation(line: 44, column: 26, scope: !121)
!121 = distinct !DILexicalBlock(scope: !117, file: !3, line: 43, column: 78)
!122 = !DILocation(line: 44, column: 5, scope: !121)
!123 = !DILocation(line: 45, column: 14, scope: !121)
!124 = !DILocation(line: 45, column: 5, scope: !121)
!125 = !DILocation(line: 46, column: 3, scope: !121)
!126 = !DILocation(line: 43, column: 74, scope: !117)
!127 = !DILocation(line: 43, column: 3, scope: !117)
!128 = distinct !{!128, !119, !129, !83}
!129 = !DILocation(line: 46, column: 3, scope: !112)
!130 = !DILocation(line: 47, column: 3, scope: !108)
