; ModuleID = 'test/DoubleFree.cpp'
source_filename = "test/DoubleFree.cpp"
target datalayout = "e-m:e-p270:32:32-p271:32:32-p272:64:64-i64:64-i128:128-f80:128-n8:16:32:64-S128"
target triple = "x86_64-unknown-linux-gnu"

@.str = private unnamed_addr constant [3 x i8] c"%d\00", align 1, !dbg !0
@testList = dso_local global [8 x ptr] [ptr @_Z5test0v, ptr @_Z5test1v, ptr @_Z5test2v, ptr @_Z5test3v, ptr @_Z5test4v, ptr @_Z5test5v, ptr @_Z5test6v, ptr @_Z5test7v], align 16, !dbg !8
@.str.1 = private unnamed_addr constant [10 x i8] c"test %ld\0A\00", align 1, !dbg !15

; Function Attrs: mustprogress noinline nounwind optnone uwtable
define dso_local void @_Z5test0v() #0 !dbg !277 {
  %1 = alloca ptr, align 8
    #dbg_declare(ptr %1, !279, !DIExpression(), !280)
  %2 = call noalias ptr @malloc(i64 noundef 4) #6, !dbg !281
  store ptr %2, ptr %1, align 8, !dbg !280
  %3 = load ptr, ptr %1, align 8, !dbg !282
  store i32 1, ptr %3, align 4, !dbg !283
  %4 = load ptr, ptr %1, align 8, !dbg !284
  call void @free(ptr noundef %4) #7, !dbg !285
  ret void, !dbg !286
}

; Function Attrs: nounwind allocsize(0)
declare noalias ptr @malloc(i64 noundef) #1

; Function Attrs: nounwind
declare void @free(ptr noundef) #2

; Function Attrs: mustprogress noinline nounwind optnone uwtable
define dso_local void @_Z5test1v() #0 !dbg !287 {
  %1 = alloca ptr, align 8
    #dbg_declare(ptr %1, !288, !DIExpression(), !289)
  %2 = call noalias ptr @malloc(i64 noundef 4) #6, !dbg !290
  store ptr %2, ptr %1, align 8, !dbg !289
  %3 = load ptr, ptr %1, align 8, !dbg !291
  store i32 1, ptr %3, align 4, !dbg !292
  %4 = load ptr, ptr %1, align 8, !dbg !293
  call void @free(ptr noundef %4) #7, !dbg !294
  %5 = load ptr, ptr %1, align 8, !dbg !295
  call void @free(ptr noundef %5) #7, !dbg !296
  %6 = load ptr, ptr %1, align 8, !dbg !297
  store i32 2, ptr %6, align 4, !dbg !298
  ret void, !dbg !299
}

; Function Attrs: mustprogress noinline optnone uwtable
define dso_local void @_Z5test2v() #3 !dbg !300 {
  %1 = alloca ptr, align 8
  %2 = alloca i32, align 4
    #dbg_declare(ptr %1, !301, !DIExpression(), !302)
  %3 = call noalias ptr @malloc(i64 noundef 4) #6, !dbg !303
  store ptr %3, ptr %1, align 8, !dbg !302
  %4 = load ptr, ptr %1, align 8, !dbg !304
  store i32 1, ptr %4, align 4, !dbg !305
  %5 = load ptr, ptr %1, align 8, !dbg !306
  call void @free(ptr noundef %5) #7, !dbg !307
    #dbg_declare(ptr %2, !308, !DIExpression(), !309)
  %6 = call i32 (ptr, ...) @__isoc23_scanf(ptr noundef @.str, ptr noundef %2), !dbg !310
  %7 = load i32, ptr %2, align 4, !dbg !311
  %8 = icmp sgt i32 %7, 0, !dbg !313
  br i1 %8, label %9, label %11, !dbg !313

9:                                                ; preds = %0
  %10 = load ptr, ptr %1, align 8, !dbg !314
  call void @free(ptr noundef %10) #7, !dbg !316
  br label %11, !dbg !317

11:                                               ; preds = %9, %0
  %12 = load ptr, ptr %1, align 8, !dbg !318
  store i32 2, ptr %12, align 4, !dbg !319
  ret void, !dbg !320
}

declare i32 @__isoc23_scanf(ptr noundef, ...) #4

; Function Attrs: mustprogress noinline nounwind optnone uwtable
define dso_local void @_Z5test3v() #0 !dbg !321 {
  %1 = alloca ptr, align 8
  %2 = alloca ptr, align 8
  %3 = alloca i32, align 4
    #dbg_declare(ptr %1, !322, !DIExpression(), !323)
  %4 = call noalias ptr @malloc(i64 noundef 4) #6, !dbg !324
  store ptr %4, ptr %1, align 8, !dbg !323
    #dbg_declare(ptr %2, !325, !DIExpression(), !326)
  %5 = call noalias ptr @malloc(i64 noundef 4) #6, !dbg !327
  store ptr %5, ptr %2, align 8, !dbg !326
  %6 = load ptr, ptr %2, align 8, !dbg !328
  store i32 2, ptr %6, align 4, !dbg !329
  %7 = load ptr, ptr %1, align 8, !dbg !330
  store i32 1, ptr %7, align 4, !dbg !331
  %8 = load ptr, ptr %1, align 8, !dbg !332
  call void @free(ptr noundef %8) #7, !dbg !333
    #dbg_declare(ptr %3, !334, !DIExpression(), !336)
  store i32 0, ptr %3, align 4, !dbg !336
  br label %9, !dbg !337

9:                                                ; preds = %14, %0
  %10 = load i32, ptr %3, align 4, !dbg !338
  %11 = icmp slt i32 %10, -1, !dbg !340
  br i1 %11, label %12, label %17, !dbg !341

12:                                               ; preds = %9
  %13 = load ptr, ptr %1, align 8, !dbg !342
  call void @free(ptr noundef %13) #7, !dbg !344
  br label %14, !dbg !345

14:                                               ; preds = %12
  %15 = load i32, ptr %3, align 4, !dbg !346
  %16 = add nsw i32 %15, 1, !dbg !346
  store i32 %16, ptr %3, align 4, !dbg !346
  br label %9, !dbg !347, !llvm.loop !348

17:                                               ; preds = %9
  %18 = load ptr, ptr %2, align 8, !dbg !351
  call void @free(ptr noundef %18) #7, !dbg !352
  %19 = load ptr, ptr %1, align 8, !dbg !353
  store i32 2, ptr %19, align 4, !dbg !354
  %20 = load ptr, ptr %2, align 8, !dbg !355
  store i32 4, ptr %20, align 4, !dbg !356
  ret void, !dbg !357
}

; Function Attrs: mustprogress noinline nounwind optnone uwtable
define dso_local void @_Z5_freePi(ptr noundef %0) #0 !dbg !358 {
  %2 = alloca ptr, align 8
  store ptr %0, ptr %2, align 8
    #dbg_declare(ptr %2, !361, !DIExpression(), !362)
  %3 = load ptr, ptr %2, align 8, !dbg !363
  call void @free(ptr noundef %3) #7, !dbg !364
  ret void, !dbg !365
}

; Function Attrs: mustprogress noinline nounwind optnone uwtable
define dso_local void @_Z5test4v() #0 !dbg !366 {
  %1 = alloca ptr, align 8
    #dbg_declare(ptr %1, !367, !DIExpression(), !368)
  %2 = call noalias ptr @malloc(i64 noundef 4) #6, !dbg !369
  store ptr %2, ptr %1, align 8, !dbg !368
  %3 = load ptr, ptr %1, align 8, !dbg !370
  store i32 1, ptr %3, align 4, !dbg !371
  %4 = load ptr, ptr %1, align 8, !dbg !372
  call void @free(ptr noundef %4) #7, !dbg !373
  %5 = load ptr, ptr %1, align 8, !dbg !374
  call void @_Z5_freePi(ptr noundef %5), !dbg !375
  %6 = load ptr, ptr %1, align 8, !dbg !376
  store i32 4, ptr %6, align 4, !dbg !377
  ret void, !dbg !378
}

; Function Attrs: mustprogress noinline nounwind optnone uwtable
define dso_local void @_Z5test5v() #0 !dbg !379 {
  %1 = alloca ptr, align 8
  %2 = alloca ptr, align 8
  %3 = alloca ptr, align 8
  %4 = alloca ptr, align 8
    #dbg_declare(ptr %1, !380, !DIExpression(), !381)
  %5 = call noalias ptr @malloc(i64 noundef 4) #6, !dbg !382
  store ptr %5, ptr %1, align 8, !dbg !381
  %6 = load ptr, ptr %1, align 8, !dbg !383
  store i32 1, ptr %6, align 4, !dbg !384
    #dbg_declare(ptr %2, !385, !DIExpression(), !386)
  %7 = load ptr, ptr %1, align 8, !dbg !387
  store ptr %7, ptr %2, align 8, !dbg !386
  %8 = load ptr, ptr %1, align 8, !dbg !388
  call void @free(ptr noundef %8) #7, !dbg !389
    #dbg_declare(ptr %3, !390, !DIExpression(), !391)
  %9 = call noalias ptr @malloc(i64 noundef 4) #6, !dbg !392
  store ptr %9, ptr %3, align 8, !dbg !391
  %10 = load ptr, ptr %3, align 8, !dbg !393
  store i32 2, ptr %10, align 4, !dbg !394
    #dbg_declare(ptr %4, !395, !DIExpression(), !396)
  %11 = call noalias ptr @malloc(i64 noundef 4) #6, !dbg !397
  store ptr %11, ptr %4, align 8, !dbg !396
  %12 = load ptr, ptr %4, align 8, !dbg !398
  store i32 3, ptr %12, align 4, !dbg !399
  %13 = load ptr, ptr %3, align 8, !dbg !400
  store ptr %13, ptr %1, align 8, !dbg !401
  %14 = load ptr, ptr %4, align 8, !dbg !402
  store ptr %14, ptr %3, align 8, !dbg !403
  %15 = load ptr, ptr %2, align 8, !dbg !404
  store ptr %15, ptr %4, align 8, !dbg !405
  %16 = load ptr, ptr %2, align 8, !dbg !406
  call void @free(ptr noundef %16) #7, !dbg !407
  ret void, !dbg !408
}

; Function Attrs: mustprogress noinline nounwind optnone uwtable
define dso_local void @_Z5test6v() #0 !dbg !409 {
  %1 = alloca ptr, align 8
  %2 = alloca ptr, align 8
  %3 = alloca ptr, align 8
  %4 = alloca ptr, align 8
    #dbg_declare(ptr %1, !410, !DIExpression(), !411)
  %5 = call noalias ptr @malloc(i64 noundef 4) #6, !dbg !412
  store ptr %5, ptr %1, align 8, !dbg !411
  %6 = load ptr, ptr %1, align 8, !dbg !413
  store i32 1, ptr %6, align 4, !dbg !414
    #dbg_declare(ptr %2, !415, !DIExpression(), !417)
  store ptr %1, ptr %2, align 8, !dbg !417
  %7 = load ptr, ptr %1, align 8, !dbg !418
  call void @free(ptr noundef %7) #7, !dbg !419
    #dbg_declare(ptr %3, !420, !DIExpression(), !421)
  %8 = call noalias ptr @malloc(i64 noundef 4) #6, !dbg !422
  store ptr %8, ptr %3, align 8, !dbg !421
  %9 = load ptr, ptr %3, align 8, !dbg !423
  store i32 2, ptr %9, align 4, !dbg !424
    #dbg_declare(ptr %4, !425, !DIExpression(), !426)
  %10 = call noalias ptr @malloc(i64 noundef 4) #6, !dbg !427
  store ptr %10, ptr %4, align 8, !dbg !426
  %11 = load ptr, ptr %4, align 8, !dbg !428
  store i32 3, ptr %11, align 4, !dbg !429
  %12 = load ptr, ptr %3, align 8, !dbg !430
  store ptr %12, ptr %1, align 8, !dbg !431
  %13 = load ptr, ptr %4, align 8, !dbg !432
  store ptr %13, ptr %3, align 8, !dbg !433
  %14 = load ptr, ptr %2, align 8, !dbg !434
  %15 = load ptr, ptr %14, align 8, !dbg !435
  store ptr %15, ptr %4, align 8, !dbg !436
  %16 = load ptr, ptr %2, align 8, !dbg !437
  %17 = load ptr, ptr %16, align 8, !dbg !438
  call void @free(ptr noundef %17) #7, !dbg !439
  %18 = load ptr, ptr %4, align 8, !dbg !440
  call void @free(ptr noundef %18) #7, !dbg !441
  %19 = load ptr, ptr %3, align 8, !dbg !442
  call void @free(ptr noundef %19) #7, !dbg !443
  ret void, !dbg !444
}

; Function Attrs: mustprogress noinline optnone uwtable
define dso_local void @_Z5test7v() #3 !dbg !445 {
  %1 = alloca i32, align 4
  %2 = alloca ptr, align 8
    #dbg_declare(ptr %1, !446, !DIExpression(), !447)
  %3 = call i32 (ptr, ...) @__isoc23_scanf(ptr noundef @.str, ptr noundef %1), !dbg !448
    #dbg_declare(ptr %2, !449, !DIExpression(), !450)
  %4 = load i32, ptr %1, align 4, !dbg !451
  %5 = sext i32 %4 to i64, !dbg !451
  %6 = mul i64 4, %5, !dbg !452
  %7 = call noalias ptr @malloc(i64 noundef %6) #6, !dbg !453
  store ptr %7, ptr %2, align 8, !dbg !450
  %8 = load ptr, ptr %2, align 8, !dbg !454
  call void @free(ptr noundef %8) #7, !dbg !455
  ret void, !dbg !456
}

; Function Attrs: mustprogress noinline norecurse optnone uwtable
define dso_local noundef i32 @main() #5 !dbg !457 {
  %1 = alloca i32, align 4
  %2 = alloca i64, align 8
  store i32 0, ptr %1, align 4
    #dbg_declare(ptr %2, !458, !DIExpression(), !460)
  store i64 0, ptr %2, align 8, !dbg !460
  br label %3, !dbg !461

3:                                                ; preds = %12, %0
  %4 = load i64, ptr %2, align 8, !dbg !462
  %5 = icmp ult i64 %4, 8, !dbg !464
  br i1 %5, label %6, label %15, !dbg !465

6:                                                ; preds = %3
  %7 = load i64, ptr %2, align 8, !dbg !466
  %8 = call i32 (ptr, ...) @printf(ptr noundef @.str.1, i64 noundef %7), !dbg !468
  %9 = load i64, ptr %2, align 8, !dbg !469
  %10 = getelementptr inbounds nuw [8 x ptr], ptr @testList, i64 0, i64 %9, !dbg !470
  %11 = load ptr, ptr %10, align 8, !dbg !470
  call void %11(), !dbg !470
  br label %12, !dbg !471

12:                                               ; preds = %6
  %13 = load i64, ptr %2, align 8, !dbg !472
  %14 = add i64 %13, 1, !dbg !472
  store i64 %14, ptr %2, align 8, !dbg !472
  br label %3, !dbg !473, !llvm.loop !474

15:                                               ; preds = %3
  ret i32 0, !dbg !476
}

declare i32 @printf(ptr noundef, ...) #4

attributes #0 = { mustprogress noinline nounwind optnone uwtable "frame-pointer"="all" "min-legal-vector-width"="0" "no-trapping-math"="true" "stack-protector-buffer-size"="8" "target-cpu"="x86-64" "target-features"="+cmov,+cx8,+fxsr,+mmx,+sse,+sse2,+x87" "tune-cpu"="generic" }
attributes #1 = { nounwind allocsize(0) "frame-pointer"="all" "no-trapping-math"="true" "stack-protector-buffer-size"="8" "target-cpu"="x86-64" "target-features"="+cmov,+cx8,+fxsr,+mmx,+sse,+sse2,+x87" "tune-cpu"="generic" }
attributes #2 = { nounwind "frame-pointer"="all" "no-trapping-math"="true" "stack-protector-buffer-size"="8" "target-cpu"="x86-64" "target-features"="+cmov,+cx8,+fxsr,+mmx,+sse,+sse2,+x87" "tune-cpu"="generic" }
attributes #3 = { mustprogress noinline optnone uwtable "frame-pointer"="all" "min-legal-vector-width"="0" "no-trapping-math"="true" "stack-protector-buffer-size"="8" "target-cpu"="x86-64" "target-features"="+cmov,+cx8,+fxsr,+mmx,+sse,+sse2,+x87" "tune-cpu"="generic" }
attributes #4 = { "frame-pointer"="all" "no-trapping-math"="true" "stack-protector-buffer-size"="8" "target-cpu"="x86-64" "target-features"="+cmov,+cx8,+fxsr,+mmx,+sse,+sse2,+x87" "tune-cpu"="generic" }
attributes #5 = { mustprogress noinline norecurse optnone uwtable "frame-pointer"="all" "min-legal-vector-width"="0" "no-trapping-math"="true" "stack-protector-buffer-size"="8" "target-cpu"="x86-64" "target-features"="+cmov,+cx8,+fxsr,+mmx,+sse,+sse2,+x87" "tune-cpu"="generic" }
attributes #6 = { nounwind allocsize(0) }
attributes #7 = { nounwind }

!llvm.dbg.cu = !{!10}
!llvm.module.flags = !{!269, !270, !271, !272, !273, !274, !275}
!llvm.ident = !{!276}

!0 = !DIGlobalVariableExpression(var: !1, expr: !DIExpression())
!1 = distinct !DIGlobalVariable(scope: null, file: !2, line: 31, type: !3, isLocal: true, isDefinition: true)
!2 = !DIFile(filename: "test/DoubleFree.cpp", directory: "/home/qiuy/OS-project248", checksumkind: CSK_MD5, checksum: "8dbb2c10d94fdd6e6f5fd9dcaf4793c0")
!3 = !DICompositeType(tag: DW_TAG_array_type, baseType: !4, size: 24, elements: !6)
!4 = !DIDerivedType(tag: DW_TAG_const_type, baseType: !5)
!5 = !DIBasicType(name: "char", size: 8, encoding: DW_ATE_signed_char)
!6 = !{!7}
!7 = !DISubrange(count: 3)
!8 = !DIGlobalVariableExpression(var: !9, expr: !DIExpression())
!9 = distinct !DIGlobalVariable(name: "testList", scope: !10, file: !2, line: 116, type: !266, isLocal: false, isDefinition: true)
!10 = distinct !DICompileUnit(language: DW_LANG_C_plus_plus_14, file: !2, producer: "clang version 21.0.0git (https://github.com/llvm/llvm-project.git 8122bb9dbe39a1dde77eb4aad76bf1c0e70b2d89)", isOptimized: false, runtimeVersion: 0, emissionKind: FullDebug, retainedTypes: !11, globals: !14, imports: !20, splitDebugInlining: false, nameTableKind: None)
!11 = !{!12}
!12 = !DIDerivedType(tag: DW_TAG_pointer_type, baseType: !13, size: 64)
!13 = !DIBasicType(name: "int", size: 32, encoding: DW_ATE_signed)
!14 = !{!0, !8, !15}
!15 = !DIGlobalVariableExpression(var: !16, expr: !DIExpression())
!16 = distinct !DIGlobalVariable(scope: null, file: !2, line: 120, type: !17, isLocal: true, isDefinition: true)
!17 = !DICompositeType(tag: DW_TAG_array_type, baseType: !4, size: 80, elements: !18)
!18 = !{!19}
!19 = !DISubrange(count: 10)
!20 = !{!21, !28, !32, !39, !43, !51, !56, !58, !64, !68, !72, !82, !84, !88, !92, !96, !101, !105, !109, !113, !117, !125, !129, !133, !135, !139, !143, !148, !154, !158, !162, !164, !172, !176, !184, !186, !190, !194, !198, !202, !207, !212, !217, !218, !219, !220, !222, !223, !224, !225, !226, !227, !228, !230, !231, !232, !233, !234, !235, !236, !237, !242, !243, !244, !245, !246, !247, !248, !249, !250, !251, !252, !253, !254, !255, !256, !257, !258, !259, !260, !261, !262, !263, !264, !265}
!21 = !DIImportedEntity(tag: DW_TAG_imported_declaration, scope: !22, entity: !23, file: !27, line: 52)
!22 = !DINamespace(name: "std", scope: null)
!23 = !DISubprogram(name: "abs", scope: !24, file: !24, line: 980, type: !25, flags: DIFlagPrototyped, spFlags: 0)
!24 = !DIFile(filename: "/usr/include/stdlib.h", directory: "", checksumkind: CSK_MD5, checksum: "775455349f6dd75df6b36d4b094321a4")
!25 = !DISubroutineType(types: !26)
!26 = !{!13, !13}
!27 = !DIFile(filename: "/usr/lib64/gcc/x86_64-pc-linux-gnu/14.2.1/../../../../include/c++/14.2.1/bits/std_abs.h", directory: "")
!28 = !DIImportedEntity(tag: DW_TAG_imported_declaration, scope: !22, entity: !29, file: !31, line: 131)
!29 = !DIDerivedType(tag: DW_TAG_typedef, name: "div_t", file: !24, line: 63, baseType: !30)
!30 = !DICompositeType(tag: DW_TAG_structure_type, file: !24, line: 59, size: 64, flags: DIFlagFwdDecl, identifier: "_ZTS5div_t")
!31 = !DIFile(filename: "/usr/lib64/gcc/x86_64-pc-linux-gnu/14.2.1/../../../../include/c++/14.2.1/cstdlib", directory: "")
!32 = !DIImportedEntity(tag: DW_TAG_imported_declaration, scope: !22, entity: !33, file: !31, line: 132)
!33 = !DIDerivedType(tag: DW_TAG_typedef, name: "ldiv_t", file: !24, line: 71, baseType: !34)
!34 = distinct !DICompositeType(tag: DW_TAG_structure_type, file: !24, line: 67, size: 128, flags: DIFlagTypePassByValue, elements: !35, identifier: "_ZTS6ldiv_t")
!35 = !{!36, !38}
!36 = !DIDerivedType(tag: DW_TAG_member, name: "quot", scope: !34, file: !24, line: 69, baseType: !37, size: 64)
!37 = !DIBasicType(name: "long", size: 64, encoding: DW_ATE_signed)
!38 = !DIDerivedType(tag: DW_TAG_member, name: "rem", scope: !34, file: !24, line: 70, baseType: !37, size: 64, offset: 64)
!39 = !DIImportedEntity(tag: DW_TAG_imported_declaration, scope: !22, entity: !40, file: !31, line: 134)
!40 = !DISubprogram(name: "abort", scope: !24, file: !24, line: 730, type: !41, flags: DIFlagPrototyped | DIFlagNoReturn, spFlags: 0)
!41 = !DISubroutineType(types: !42)
!42 = !{null}
!43 = !DIImportedEntity(tag: DW_TAG_imported_declaration, scope: !22, entity: !44, file: !31, line: 136)
!44 = !DISubprogram(name: "aligned_alloc", scope: !24, file: !24, line: 724, type: !45, flags: DIFlagPrototyped, spFlags: 0)
!45 = !DISubroutineType(types: !46)
!46 = !{!47, !48, !48}
!47 = !DIDerivedType(tag: DW_TAG_pointer_type, baseType: null, size: 64)
!48 = !DIDerivedType(tag: DW_TAG_typedef, name: "size_t", file: !49, line: 18, baseType: !50)
!49 = !DIFile(filename: "/usr/local/lib/clang/21/include/__stddef_size_t.h", directory: "", checksumkind: CSK_MD5, checksum: "2c44e821a2b1951cde2eb0fb2e656867")
!50 = !DIBasicType(name: "unsigned long", size: 64, encoding: DW_ATE_unsigned)
!51 = !DIImportedEntity(tag: DW_TAG_imported_declaration, scope: !22, entity: !52, file: !31, line: 138)
!52 = !DISubprogram(name: "atexit", scope: !24, file: !24, line: 734, type: !53, flags: DIFlagPrototyped, spFlags: 0)
!53 = !DISubroutineType(types: !54)
!54 = !{!13, !55}
!55 = !DIDerivedType(tag: DW_TAG_pointer_type, baseType: !41, size: 64)
!56 = !DIImportedEntity(tag: DW_TAG_imported_declaration, scope: !22, entity: !57, file: !31, line: 141)
!57 = !DISubprogram(name: "at_quick_exit", scope: !24, file: !24, line: 739, type: !53, flags: DIFlagPrototyped, spFlags: 0)
!58 = !DIImportedEntity(tag: DW_TAG_imported_declaration, scope: !22, entity: !59, file: !31, line: 144)
!59 = !DISubprogram(name: "atof", scope: !24, file: !24, line: 102, type: !60, flags: DIFlagPrototyped, spFlags: 0)
!60 = !DISubroutineType(types: !61)
!61 = !{!62, !63}
!62 = !DIBasicType(name: "double", size: 64, encoding: DW_ATE_float)
!63 = !DIDerivedType(tag: DW_TAG_pointer_type, baseType: !4, size: 64)
!64 = !DIImportedEntity(tag: DW_TAG_imported_declaration, scope: !22, entity: !65, file: !31, line: 145)
!65 = !DISubprogram(name: "atoi", scope: !24, file: !24, line: 105, type: !66, flags: DIFlagPrototyped, spFlags: 0)
!66 = !DISubroutineType(types: !67)
!67 = !{!13, !63}
!68 = !DIImportedEntity(tag: DW_TAG_imported_declaration, scope: !22, entity: !69, file: !31, line: 146)
!69 = !DISubprogram(name: "atol", scope: !24, file: !24, line: 108, type: !70, flags: DIFlagPrototyped, spFlags: 0)
!70 = !DISubroutineType(types: !71)
!71 = !{!37, !63}
!72 = !DIImportedEntity(tag: DW_TAG_imported_declaration, scope: !22, entity: !73, file: !31, line: 147)
!73 = !DISubprogram(name: "bsearch", scope: !24, file: !24, line: 960, type: !74, flags: DIFlagPrototyped, spFlags: 0)
!74 = !DISubroutineType(types: !75)
!75 = !{!47, !76, !76, !48, !48, !78}
!76 = !DIDerivedType(tag: DW_TAG_pointer_type, baseType: !77, size: 64)
!77 = !DIDerivedType(tag: DW_TAG_const_type, baseType: null)
!78 = !DIDerivedType(tag: DW_TAG_typedef, name: "__compar_fn_t", file: !24, line: 948, baseType: !79)
!79 = !DIDerivedType(tag: DW_TAG_pointer_type, baseType: !80, size: 64)
!80 = !DISubroutineType(types: !81)
!81 = !{!13, !76, !76}
!82 = !DIImportedEntity(tag: DW_TAG_imported_declaration, scope: !22, entity: !83, file: !31, line: 148)
!83 = !DISubprogram(name: "calloc", scope: !24, file: !24, line: 675, type: !45, flags: DIFlagPrototyped, spFlags: 0)
!84 = !DIImportedEntity(tag: DW_TAG_imported_declaration, scope: !22, entity: !85, file: !31, line: 149)
!85 = !DISubprogram(name: "div", scope: !24, file: !24, line: 992, type: !86, flags: DIFlagPrototyped, spFlags: 0)
!86 = !DISubroutineType(types: !87)
!87 = !{!29, !13, !13}
!88 = !DIImportedEntity(tag: DW_TAG_imported_declaration, scope: !22, entity: !89, file: !31, line: 150)
!89 = !DISubprogram(name: "exit", scope: !24, file: !24, line: 756, type: !90, flags: DIFlagPrototyped | DIFlagNoReturn, spFlags: 0)
!90 = !DISubroutineType(types: !91)
!91 = !{null, !13}
!92 = !DIImportedEntity(tag: DW_TAG_imported_declaration, scope: !22, entity: !93, file: !31, line: 151)
!93 = !DISubprogram(name: "free", scope: !24, file: !24, line: 687, type: !94, flags: DIFlagPrototyped, spFlags: 0)
!94 = !DISubroutineType(types: !95)
!95 = !{null, !47}
!96 = !DIImportedEntity(tag: DW_TAG_imported_declaration, scope: !22, entity: !97, file: !31, line: 152)
!97 = !DISubprogram(name: "getenv", scope: !24, file: !24, line: 773, type: !98, flags: DIFlagPrototyped, spFlags: 0)
!98 = !DISubroutineType(types: !99)
!99 = !{!100, !63}
!100 = !DIDerivedType(tag: DW_TAG_pointer_type, baseType: !5, size: 64)
!101 = !DIImportedEntity(tag: DW_TAG_imported_declaration, scope: !22, entity: !102, file: !31, line: 153)
!102 = !DISubprogram(name: "labs", scope: !24, file: !24, line: 981, type: !103, flags: DIFlagPrototyped, spFlags: 0)
!103 = !DISubroutineType(types: !104)
!104 = !{!37, !37}
!105 = !DIImportedEntity(tag: DW_TAG_imported_declaration, scope: !22, entity: !106, file: !31, line: 154)
!106 = !DISubprogram(name: "ldiv", scope: !24, file: !24, line: 994, type: !107, flags: DIFlagPrototyped, spFlags: 0)
!107 = !DISubroutineType(types: !108)
!108 = !{!33, !37, !37}
!109 = !DIImportedEntity(tag: DW_TAG_imported_declaration, scope: !22, entity: !110, file: !31, line: 155)
!110 = !DISubprogram(name: "malloc", scope: !24, file: !24, line: 672, type: !111, flags: DIFlagPrototyped, spFlags: 0)
!111 = !DISubroutineType(types: !112)
!112 = !{!47, !48}
!113 = !DIImportedEntity(tag: DW_TAG_imported_declaration, scope: !22, entity: !114, file: !31, line: 157)
!114 = !DISubprogram(name: "mblen", scope: !24, file: !24, line: 1062, type: !115, flags: DIFlagPrototyped, spFlags: 0)
!115 = !DISubroutineType(types: !116)
!116 = !{!13, !63, !48}
!117 = !DIImportedEntity(tag: DW_TAG_imported_declaration, scope: !22, entity: !118, file: !31, line: 158)
!118 = !DISubprogram(name: "mbstowcs", scope: !24, file: !24, line: 1073, type: !119, flags: DIFlagPrototyped, spFlags: 0)
!119 = !DISubroutineType(types: !120)
!120 = !{!48, !121, !124, !48}
!121 = !DIDerivedType(tag: DW_TAG_restrict_type, baseType: !122)
!122 = !DIDerivedType(tag: DW_TAG_pointer_type, baseType: !123, size: 64)
!123 = !DIBasicType(name: "wchar_t", size: 32, encoding: DW_ATE_signed)
!124 = !DIDerivedType(tag: DW_TAG_restrict_type, baseType: !63)
!125 = !DIImportedEntity(tag: DW_TAG_imported_declaration, scope: !22, entity: !126, file: !31, line: 159)
!126 = !DISubprogram(name: "mbtowc", scope: !24, file: !24, line: 1065, type: !127, flags: DIFlagPrototyped, spFlags: 0)
!127 = !DISubroutineType(types: !128)
!128 = !{!13, !121, !124, !48}
!129 = !DIImportedEntity(tag: DW_TAG_imported_declaration, scope: !22, entity: !130, file: !31, line: 161)
!130 = !DISubprogram(name: "qsort", scope: !24, file: !24, line: 970, type: !131, flags: DIFlagPrototyped, spFlags: 0)
!131 = !DISubroutineType(types: !132)
!132 = !{null, !47, !48, !48, !78}
!133 = !DIImportedEntity(tag: DW_TAG_imported_declaration, scope: !22, entity: !134, file: !31, line: 164)
!134 = !DISubprogram(name: "quick_exit", scope: !24, file: !24, line: 762, type: !90, flags: DIFlagPrototyped | DIFlagNoReturn, spFlags: 0)
!135 = !DIImportedEntity(tag: DW_TAG_imported_declaration, scope: !22, entity: !136, file: !31, line: 167)
!136 = !DISubprogram(name: "rand", scope: !24, file: !24, line: 573, type: !137, flags: DIFlagPrototyped, spFlags: 0)
!137 = !DISubroutineType(types: !138)
!138 = !{!13}
!139 = !DIImportedEntity(tag: DW_TAG_imported_declaration, scope: !22, entity: !140, file: !31, line: 168)
!140 = !DISubprogram(name: "realloc", scope: !24, file: !24, line: 683, type: !141, flags: DIFlagPrototyped, spFlags: 0)
!141 = !DISubroutineType(types: !142)
!142 = !{!47, !47, !48}
!143 = !DIImportedEntity(tag: DW_TAG_imported_declaration, scope: !22, entity: !144, file: !31, line: 169)
!144 = !DISubprogram(name: "srand", scope: !24, file: !24, line: 575, type: !145, flags: DIFlagPrototyped, spFlags: 0)
!145 = !DISubroutineType(types: !146)
!146 = !{null, !147}
!147 = !DIBasicType(name: "unsigned int", size: 32, encoding: DW_ATE_unsigned)
!148 = !DIImportedEntity(tag: DW_TAG_imported_declaration, scope: !22, entity: !149, file: !31, line: 170)
!149 = !DISubprogram(name: "strtod", scope: !24, file: !24, line: 118, type: !150, flags: DIFlagPrototyped, spFlags: 0)
!150 = !DISubroutineType(types: !151)
!151 = !{!62, !124, !152}
!152 = !DIDerivedType(tag: DW_TAG_restrict_type, baseType: !153)
!153 = !DIDerivedType(tag: DW_TAG_pointer_type, baseType: !100, size: 64)
!154 = !DIImportedEntity(tag: DW_TAG_imported_declaration, scope: !22, entity: !155, file: !31, line: 171)
!155 = !DISubprogram(name: "strtol", linkageName: "__isoc23_strtol", scope: !24, file: !24, line: 215, type: !156, flags: DIFlagPrototyped, spFlags: 0)
!156 = !DISubroutineType(types: !157)
!157 = !{!37, !124, !152, !13}
!158 = !DIImportedEntity(tag: DW_TAG_imported_declaration, scope: !22, entity: !159, file: !31, line: 172)
!159 = !DISubprogram(name: "strtoul", linkageName: "__isoc23_strtoul", scope: !24, file: !24, line: 219, type: !160, flags: DIFlagPrototyped, spFlags: 0)
!160 = !DISubroutineType(types: !161)
!161 = !{!50, !124, !152, !13}
!162 = !DIImportedEntity(tag: DW_TAG_imported_declaration, scope: !22, entity: !163, file: !31, line: 173)
!163 = !DISubprogram(name: "system", scope: !24, file: !24, line: 923, type: !66, flags: DIFlagPrototyped, spFlags: 0)
!164 = !DIImportedEntity(tag: DW_TAG_imported_declaration, scope: !22, entity: !165, file: !31, line: 175)
!165 = !DISubprogram(name: "wcstombs", scope: !24, file: !24, line: 1077, type: !166, flags: DIFlagPrototyped, spFlags: 0)
!166 = !DISubroutineType(types: !167)
!167 = !{!48, !168, !169, !48}
!168 = !DIDerivedType(tag: DW_TAG_restrict_type, baseType: !100)
!169 = !DIDerivedType(tag: DW_TAG_restrict_type, baseType: !170)
!170 = !DIDerivedType(tag: DW_TAG_pointer_type, baseType: !171, size: 64)
!171 = !DIDerivedType(tag: DW_TAG_const_type, baseType: !123)
!172 = !DIImportedEntity(tag: DW_TAG_imported_declaration, scope: !22, entity: !173, file: !31, line: 176)
!173 = !DISubprogram(name: "wctomb", scope: !24, file: !24, line: 1069, type: !174, flags: DIFlagPrototyped, spFlags: 0)
!174 = !DISubroutineType(types: !175)
!175 = !{!13, !100, !123}
!176 = !DIImportedEntity(tag: DW_TAG_imported_declaration, scope: !177, entity: !178, file: !31, line: 204)
!177 = !DINamespace(name: "__gnu_cxx", scope: null)
!178 = !DIDerivedType(tag: DW_TAG_typedef, name: "lldiv_t", file: !24, line: 81, baseType: !179)
!179 = distinct !DICompositeType(tag: DW_TAG_structure_type, file: !24, line: 77, size: 128, flags: DIFlagTypePassByValue, elements: !180, identifier: "_ZTS7lldiv_t")
!180 = !{!181, !183}
!181 = !DIDerivedType(tag: DW_TAG_member, name: "quot", scope: !179, file: !24, line: 79, baseType: !182, size: 64)
!182 = !DIBasicType(name: "long long", size: 64, encoding: DW_ATE_signed)
!183 = !DIDerivedType(tag: DW_TAG_member, name: "rem", scope: !179, file: !24, line: 80, baseType: !182, size: 64, offset: 64)
!184 = !DIImportedEntity(tag: DW_TAG_imported_declaration, scope: !177, entity: !185, file: !31, line: 210)
!185 = !DISubprogram(name: "_Exit", scope: !24, file: !24, line: 768, type: !90, flags: DIFlagPrototyped | DIFlagNoReturn, spFlags: 0)
!186 = !DIImportedEntity(tag: DW_TAG_imported_declaration, scope: !177, entity: !187, file: !31, line: 216)
!187 = !DISubprogram(name: "llabs", scope: !24, file: !24, line: 984, type: !188, flags: DIFlagPrototyped, spFlags: 0)
!188 = !DISubroutineType(types: !189)
!189 = !{!182, !182}
!190 = !DIImportedEntity(tag: DW_TAG_imported_declaration, scope: !177, entity: !191, file: !31, line: 222)
!191 = !DISubprogram(name: "lldiv", scope: !24, file: !24, line: 998, type: !192, flags: DIFlagPrototyped, spFlags: 0)
!192 = !DISubroutineType(types: !193)
!193 = !{!178, !182, !182}
!194 = !DIImportedEntity(tag: DW_TAG_imported_declaration, scope: !177, entity: !195, file: !31, line: 234)
!195 = !DISubprogram(name: "atoll", scope: !24, file: !24, line: 113, type: !196, flags: DIFlagPrototyped, spFlags: 0)
!196 = !DISubroutineType(types: !197)
!197 = !{!182, !63}
!198 = !DIImportedEntity(tag: DW_TAG_imported_declaration, scope: !177, entity: !199, file: !31, line: 235)
!199 = !DISubprogram(name: "strtoll", linkageName: "__isoc23_strtoll", scope: !24, file: !24, line: 238, type: !200, flags: DIFlagPrototyped, spFlags: 0)
!200 = !DISubroutineType(types: !201)
!201 = !{!182, !124, !152, !13}
!202 = !DIImportedEntity(tag: DW_TAG_imported_declaration, scope: !177, entity: !203, file: !31, line: 236)
!203 = !DISubprogram(name: "strtoull", linkageName: "__isoc23_strtoull", scope: !24, file: !24, line: 243, type: !204, flags: DIFlagPrototyped, spFlags: 0)
!204 = !DISubroutineType(types: !205)
!205 = !{!206, !124, !152, !13}
!206 = !DIBasicType(name: "unsigned long long", size: 64, encoding: DW_ATE_unsigned)
!207 = !DIImportedEntity(tag: DW_TAG_imported_declaration, scope: !177, entity: !208, file: !31, line: 238)
!208 = !DISubprogram(name: "strtof", scope: !24, file: !24, line: 124, type: !209, flags: DIFlagPrototyped, spFlags: 0)
!209 = !DISubroutineType(types: !210)
!210 = !{!211, !124, !152}
!211 = !DIBasicType(name: "float", size: 32, encoding: DW_ATE_float)
!212 = !DIImportedEntity(tag: DW_TAG_imported_declaration, scope: !177, entity: !213, file: !31, line: 239)
!213 = !DISubprogram(name: "strtold", scope: !24, file: !24, line: 127, type: !214, flags: DIFlagPrototyped, spFlags: 0)
!214 = !DISubroutineType(types: !215)
!215 = !{!216, !124, !152}
!216 = !DIBasicType(name: "long double", size: 128, encoding: DW_ATE_float)
!217 = !DIImportedEntity(tag: DW_TAG_imported_declaration, scope: !22, entity: !178, file: !31, line: 247)
!218 = !DIImportedEntity(tag: DW_TAG_imported_declaration, scope: !22, entity: !185, file: !31, line: 249)
!219 = !DIImportedEntity(tag: DW_TAG_imported_declaration, scope: !22, entity: !187, file: !31, line: 251)
!220 = !DIImportedEntity(tag: DW_TAG_imported_declaration, scope: !22, entity: !221, file: !31, line: 252)
!221 = !DISubprogram(name: "div", linkageName: "_ZN9__gnu_cxx3divExx", scope: !177, file: !31, line: 219, type: !192, flags: DIFlagPrototyped, spFlags: 0)
!222 = !DIImportedEntity(tag: DW_TAG_imported_declaration, scope: !22, entity: !191, file: !31, line: 253)
!223 = !DIImportedEntity(tag: DW_TAG_imported_declaration, scope: !22, entity: !195, file: !31, line: 255)
!224 = !DIImportedEntity(tag: DW_TAG_imported_declaration, scope: !22, entity: !208, file: !31, line: 256)
!225 = !DIImportedEntity(tag: DW_TAG_imported_declaration, scope: !22, entity: !199, file: !31, line: 257)
!226 = !DIImportedEntity(tag: DW_TAG_imported_declaration, scope: !22, entity: !203, file: !31, line: 258)
!227 = !DIImportedEntity(tag: DW_TAG_imported_declaration, scope: !22, entity: !213, file: !31, line: 259)
!228 = !DIImportedEntity(tag: DW_TAG_imported_declaration, scope: !10, entity: !40, file: !229, line: 38)
!229 = !DIFile(filename: "/usr/lib64/gcc/x86_64-pc-linux-gnu/14.2.1/../../../../include/c++/14.2.1/stdlib.h", directory: "", checksumkind: CSK_MD5, checksum: "1f96f7dcc55c9928a1405539766e004f")
!230 = !DIImportedEntity(tag: DW_TAG_imported_declaration, scope: !10, entity: !52, file: !229, line: 39)
!231 = !DIImportedEntity(tag: DW_TAG_imported_declaration, scope: !10, entity: !89, file: !229, line: 40)
!232 = !DIImportedEntity(tag: DW_TAG_imported_declaration, scope: !10, entity: !57, file: !229, line: 43)
!233 = !DIImportedEntity(tag: DW_TAG_imported_declaration, scope: !10, entity: !134, file: !229, line: 46)
!234 = !DIImportedEntity(tag: DW_TAG_imported_declaration, scope: !10, entity: !185, file: !229, line: 49)
!235 = !DIImportedEntity(tag: DW_TAG_imported_declaration, scope: !10, entity: !29, file: !229, line: 54)
!236 = !DIImportedEntity(tag: DW_TAG_imported_declaration, scope: !10, entity: !33, file: !229, line: 55)
!237 = !DIImportedEntity(tag: DW_TAG_imported_declaration, scope: !10, entity: !238, file: !229, line: 57)
!238 = !DISubprogram(name: "abs", linkageName: "_ZSt3absg", scope: !22, file: !27, line: 137, type: !239, flags: DIFlagPrototyped, spFlags: 0)
!239 = !DISubroutineType(types: !240)
!240 = !{!241, !241}
!241 = !DIBasicType(name: "__float128", size: 128, encoding: DW_ATE_float)
!242 = !DIImportedEntity(tag: DW_TAG_imported_declaration, scope: !10, entity: !59, file: !229, line: 58)
!243 = !DIImportedEntity(tag: DW_TAG_imported_declaration, scope: !10, entity: !65, file: !229, line: 59)
!244 = !DIImportedEntity(tag: DW_TAG_imported_declaration, scope: !10, entity: !69, file: !229, line: 60)
!245 = !DIImportedEntity(tag: DW_TAG_imported_declaration, scope: !10, entity: !73, file: !229, line: 61)
!246 = !DIImportedEntity(tag: DW_TAG_imported_declaration, scope: !10, entity: !83, file: !229, line: 62)
!247 = !DIImportedEntity(tag: DW_TAG_imported_declaration, scope: !10, entity: !221, file: !229, line: 63)
!248 = !DIImportedEntity(tag: DW_TAG_imported_declaration, scope: !10, entity: !93, file: !229, line: 64)
!249 = !DIImportedEntity(tag: DW_TAG_imported_declaration, scope: !10, entity: !97, file: !229, line: 65)
!250 = !DIImportedEntity(tag: DW_TAG_imported_declaration, scope: !10, entity: !102, file: !229, line: 66)
!251 = !DIImportedEntity(tag: DW_TAG_imported_declaration, scope: !10, entity: !106, file: !229, line: 67)
!252 = !DIImportedEntity(tag: DW_TAG_imported_declaration, scope: !10, entity: !110, file: !229, line: 68)
!253 = !DIImportedEntity(tag: DW_TAG_imported_declaration, scope: !10, entity: !114, file: !229, line: 70)
!254 = !DIImportedEntity(tag: DW_TAG_imported_declaration, scope: !10, entity: !118, file: !229, line: 71)
!255 = !DIImportedEntity(tag: DW_TAG_imported_declaration, scope: !10, entity: !126, file: !229, line: 72)
!256 = !DIImportedEntity(tag: DW_TAG_imported_declaration, scope: !10, entity: !130, file: !229, line: 74)
!257 = !DIImportedEntity(tag: DW_TAG_imported_declaration, scope: !10, entity: !136, file: !229, line: 75)
!258 = !DIImportedEntity(tag: DW_TAG_imported_declaration, scope: !10, entity: !140, file: !229, line: 76)
!259 = !DIImportedEntity(tag: DW_TAG_imported_declaration, scope: !10, entity: !144, file: !229, line: 77)
!260 = !DIImportedEntity(tag: DW_TAG_imported_declaration, scope: !10, entity: !149, file: !229, line: 78)
!261 = !DIImportedEntity(tag: DW_TAG_imported_declaration, scope: !10, entity: !155, file: !229, line: 79)
!262 = !DIImportedEntity(tag: DW_TAG_imported_declaration, scope: !10, entity: !159, file: !229, line: 80)
!263 = !DIImportedEntity(tag: DW_TAG_imported_declaration, scope: !10, entity: !163, file: !229, line: 81)
!264 = !DIImportedEntity(tag: DW_TAG_imported_declaration, scope: !10, entity: !165, file: !229, line: 83)
!265 = !DIImportedEntity(tag: DW_TAG_imported_declaration, scope: !10, entity: !173, file: !229, line: 84)
!266 = !DICompositeType(tag: DW_TAG_array_type, baseType: !55, size: 512, elements: !267)
!267 = !{!268}
!268 = !DISubrange(count: 8)
!269 = !{i32 7, !"Dwarf Version", i32 5}
!270 = !{i32 2, !"Debug Info Version", i32 3}
!271 = !{i32 1, !"wchar_size", i32 4}
!272 = !{i32 8, !"PIC Level", i32 2}
!273 = !{i32 7, !"PIE Level", i32 2}
!274 = !{i32 7, !"uwtable", i32 2}
!275 = !{i32 7, !"frame-pointer", i32 2}
!276 = !{!"clang version 21.0.0git (https://github.com/llvm/llvm-project.git 8122bb9dbe39a1dde77eb4aad76bf1c0e70b2d89)"}
!277 = distinct !DISubprogram(name: "test0", linkageName: "_Z5test0v", scope: !2, file: !2, line: 8, type: !41, scopeLine: 8, flags: DIFlagPrototyped, spFlags: DISPFlagDefinition, unit: !10, retainedNodes: !278)
!278 = !{}
!279 = !DILocalVariable(name: "x", scope: !277, file: !2, line: 9, type: !12)
!280 = !DILocation(line: 9, column: 8, scope: !277)
!281 = !DILocation(line: 9, column: 19, scope: !277)
!282 = !DILocation(line: 10, column: 4, scope: !277)
!283 = !DILocation(line: 10, column: 6, scope: !277)
!284 = !DILocation(line: 11, column: 8, scope: !277)
!285 = !DILocation(line: 11, column: 3, scope: !277)
!286 = !DILocation(line: 12, column: 1, scope: !277)
!287 = distinct !DISubprogram(name: "test1", linkageName: "_Z5test1v", scope: !2, file: !2, line: 15, type: !41, scopeLine: 15, flags: DIFlagPrototyped, spFlags: DISPFlagDefinition, unit: !10, retainedNodes: !278)
!288 = !DILocalVariable(name: "x", scope: !287, file: !2, line: 16, type: !12)
!289 = !DILocation(line: 16, column: 8, scope: !287)
!290 = !DILocation(line: 16, column: 19, scope: !287)
!291 = !DILocation(line: 17, column: 4, scope: !287)
!292 = !DILocation(line: 17, column: 6, scope: !287)
!293 = !DILocation(line: 18, column: 8, scope: !287)
!294 = !DILocation(line: 18, column: 3, scope: !287)
!295 = !DILocation(line: 20, column: 8, scope: !287)
!296 = !DILocation(line: 20, column: 3, scope: !287)
!297 = !DILocation(line: 22, column: 4, scope: !287)
!298 = !DILocation(line: 22, column: 6, scope: !287)
!299 = !DILocation(line: 23, column: 1, scope: !287)
!300 = distinct !DISubprogram(name: "test2", linkageName: "_Z5test2v", scope: !2, file: !2, line: 26, type: !41, scopeLine: 26, flags: DIFlagPrototyped, spFlags: DISPFlagDefinition, unit: !10, retainedNodes: !278)
!301 = !DILocalVariable(name: "x", scope: !300, file: !2, line: 27, type: !12)
!302 = !DILocation(line: 27, column: 8, scope: !300)
!303 = !DILocation(line: 27, column: 19, scope: !300)
!304 = !DILocation(line: 28, column: 4, scope: !300)
!305 = !DILocation(line: 28, column: 6, scope: !300)
!306 = !DILocation(line: 29, column: 8, scope: !300)
!307 = !DILocation(line: 29, column: 3, scope: !300)
!308 = !DILocalVariable(name: "n", scope: !300, file: !2, line: 30, type: !13)
!309 = !DILocation(line: 30, column: 7, scope: !300)
!310 = !DILocation(line: 31, column: 3, scope: !300)
!311 = !DILocation(line: 32, column: 7, scope: !312)
!312 = distinct !DILexicalBlock(scope: !300, file: !2, line: 32, column: 7)
!313 = !DILocation(line: 32, column: 9, scope: !312)
!314 = !DILocation(line: 34, column: 10, scope: !315)
!315 = distinct !DILexicalBlock(scope: !312, file: !2, line: 32, column: 14)
!316 = !DILocation(line: 34, column: 5, scope: !315)
!317 = !DILocation(line: 35, column: 3, scope: !315)
!318 = !DILocation(line: 37, column: 4, scope: !300)
!319 = !DILocation(line: 37, column: 6, scope: !300)
!320 = !DILocation(line: 38, column: 1, scope: !300)
!321 = distinct !DISubprogram(name: "test3", linkageName: "_Z5test3v", scope: !2, file: !2, line: 41, type: !41, scopeLine: 41, flags: DIFlagPrototyped, spFlags: DISPFlagDefinition, unit: !10, retainedNodes: !278)
!322 = !DILocalVariable(name: "x", scope: !321, file: !2, line: 42, type: !12)
!323 = !DILocation(line: 42, column: 8, scope: !321)
!324 = !DILocation(line: 42, column: 19, scope: !321)
!325 = !DILocalVariable(name: "y", scope: !321, file: !2, line: 43, type: !12)
!326 = !DILocation(line: 43, column: 8, scope: !321)
!327 = !DILocation(line: 43, column: 19, scope: !321)
!328 = !DILocation(line: 44, column: 4, scope: !321)
!329 = !DILocation(line: 44, column: 6, scope: !321)
!330 = !DILocation(line: 45, column: 4, scope: !321)
!331 = !DILocation(line: 45, column: 6, scope: !321)
!332 = !DILocation(line: 46, column: 8, scope: !321)
!333 = !DILocation(line: 46, column: 3, scope: !321)
!334 = !DILocalVariable(name: "i", scope: !335, file: !2, line: 47, type: !13)
!335 = distinct !DILexicalBlock(scope: !321, file: !2, line: 47, column: 3)
!336 = !DILocation(line: 47, column: 12, scope: !335)
!337 = !DILocation(line: 47, column: 8, scope: !335)
!338 = !DILocation(line: 47, column: 19, scope: !339)
!339 = distinct !DILexicalBlock(scope: !335, file: !2, line: 47, column: 3)
!340 = !DILocation(line: 47, column: 21, scope: !339)
!341 = !DILocation(line: 47, column: 3, scope: !335)
!342 = !DILocation(line: 49, column: 10, scope: !343)
!343 = distinct !DILexicalBlock(scope: !339, file: !2, line: 47, column: 32)
!344 = !DILocation(line: 49, column: 5, scope: !343)
!345 = !DILocation(line: 50, column: 3, scope: !343)
!346 = !DILocation(line: 47, column: 28, scope: !339)
!347 = !DILocation(line: 47, column: 3, scope: !339)
!348 = distinct !{!348, !341, !349, !350}
!349 = !DILocation(line: 50, column: 3, scope: !335)
!350 = !{!"llvm.loop.mustprogress"}
!351 = !DILocation(line: 51, column: 8, scope: !321)
!352 = !DILocation(line: 51, column: 3, scope: !321)
!353 = !DILocation(line: 53, column: 4, scope: !321)
!354 = !DILocation(line: 53, column: 6, scope: !321)
!355 = !DILocation(line: 54, column: 4, scope: !321)
!356 = !DILocation(line: 54, column: 6, scope: !321)
!357 = !DILocation(line: 55, column: 1, scope: !321)
!358 = distinct !DISubprogram(name: "_free", linkageName: "_Z5_freePi", scope: !2, file: !2, line: 59, type: !359, scopeLine: 59, flags: DIFlagPrototyped, spFlags: DISPFlagDefinition, unit: !10, retainedNodes: !278)
!359 = !DISubroutineType(types: !360)
!360 = !{null, !12}
!361 = !DILocalVariable(name: "x", arg: 1, scope: !358, file: !2, line: 59, type: !12)
!362 = !DILocation(line: 59, column: 17, scope: !358)
!363 = !DILocation(line: 59, column: 27, scope: !358)
!364 = !DILocation(line: 59, column: 22, scope: !358)
!365 = !DILocation(line: 59, column: 31, scope: !358)
!366 = distinct !DISubprogram(name: "test4", linkageName: "_Z5test4v", scope: !2, file: !2, line: 60, type: !41, scopeLine: 60, flags: DIFlagPrototyped, spFlags: DISPFlagDefinition, unit: !10, retainedNodes: !278)
!367 = !DILocalVariable(name: "x", scope: !366, file: !2, line: 61, type: !12)
!368 = !DILocation(line: 61, column: 8, scope: !366)
!369 = !DILocation(line: 61, column: 19, scope: !366)
!370 = !DILocation(line: 62, column: 4, scope: !366)
!371 = !DILocation(line: 62, column: 6, scope: !366)
!372 = !DILocation(line: 63, column: 8, scope: !366)
!373 = !DILocation(line: 63, column: 3, scope: !366)
!374 = !DILocation(line: 65, column: 9, scope: !366)
!375 = !DILocation(line: 65, column: 3, scope: !366)
!376 = !DILocation(line: 66, column: 4, scope: !366)
!377 = !DILocation(line: 66, column: 6, scope: !366)
!378 = !DILocation(line: 67, column: 1, scope: !366)
!379 = distinct !DISubprogram(name: "test5", linkageName: "_Z5test5v", scope: !2, file: !2, line: 70, type: !41, scopeLine: 70, flags: DIFlagPrototyped, spFlags: DISPFlagDefinition, unit: !10, retainedNodes: !278)
!380 = !DILocalVariable(name: "x", scope: !379, file: !2, line: 71, type: !12)
!381 = !DILocation(line: 71, column: 8, scope: !379)
!382 = !DILocation(line: 71, column: 19, scope: !379)
!383 = !DILocation(line: 72, column: 4, scope: !379)
!384 = !DILocation(line: 72, column: 6, scope: !379)
!385 = !DILocalVariable(name: "y", scope: !379, file: !2, line: 73, type: !12)
!386 = !DILocation(line: 73, column: 8, scope: !379)
!387 = !DILocation(line: 73, column: 12, scope: !379)
!388 = !DILocation(line: 74, column: 8, scope: !379)
!389 = !DILocation(line: 74, column: 3, scope: !379)
!390 = !DILocalVariable(name: "z", scope: !379, file: !2, line: 76, type: !12)
!391 = !DILocation(line: 76, column: 8, scope: !379)
!392 = !DILocation(line: 76, column: 19, scope: !379)
!393 = !DILocation(line: 77, column: 4, scope: !379)
!394 = !DILocation(line: 77, column: 6, scope: !379)
!395 = !DILocalVariable(name: "w", scope: !379, file: !2, line: 78, type: !12)
!396 = !DILocation(line: 78, column: 8, scope: !379)
!397 = !DILocation(line: 78, column: 19, scope: !379)
!398 = !DILocation(line: 79, column: 4, scope: !379)
!399 = !DILocation(line: 79, column: 6, scope: !379)
!400 = !DILocation(line: 80, column: 7, scope: !379)
!401 = !DILocation(line: 80, column: 5, scope: !379)
!402 = !DILocation(line: 81, column: 7, scope: !379)
!403 = !DILocation(line: 81, column: 5, scope: !379)
!404 = !DILocation(line: 82, column: 7, scope: !379)
!405 = !DILocation(line: 82, column: 5, scope: !379)
!406 = !DILocation(line: 84, column: 8, scope: !379)
!407 = !DILocation(line: 84, column: 3, scope: !379)
!408 = !DILocation(line: 85, column: 1, scope: !379)
!409 = distinct !DISubprogram(name: "test6", linkageName: "_Z5test6v", scope: !2, file: !2, line: 88, type: !41, scopeLine: 88, flags: DIFlagPrototyped, spFlags: DISPFlagDefinition, unit: !10, retainedNodes: !278)
!410 = !DILocalVariable(name: "x", scope: !409, file: !2, line: 89, type: !12)
!411 = !DILocation(line: 89, column: 8, scope: !409)
!412 = !DILocation(line: 89, column: 19, scope: !409)
!413 = !DILocation(line: 90, column: 4, scope: !409)
!414 = !DILocation(line: 90, column: 6, scope: !409)
!415 = !DILocalVariable(name: "y", scope: !409, file: !2, line: 91, type: !416)
!416 = !DIDerivedType(tag: DW_TAG_pointer_type, baseType: !12, size: 64)
!417 = !DILocation(line: 91, column: 9, scope: !409)
!418 = !DILocation(line: 92, column: 8, scope: !409)
!419 = !DILocation(line: 92, column: 3, scope: !409)
!420 = !DILocalVariable(name: "z", scope: !409, file: !2, line: 94, type: !12)
!421 = !DILocation(line: 94, column: 8, scope: !409)
!422 = !DILocation(line: 94, column: 19, scope: !409)
!423 = !DILocation(line: 95, column: 4, scope: !409)
!424 = !DILocation(line: 95, column: 6, scope: !409)
!425 = !DILocalVariable(name: "w", scope: !409, file: !2, line: 96, type: !12)
!426 = !DILocation(line: 96, column: 8, scope: !409)
!427 = !DILocation(line: 96, column: 19, scope: !409)
!428 = !DILocation(line: 97, column: 4, scope: !409)
!429 = !DILocation(line: 97, column: 6, scope: !409)
!430 = !DILocation(line: 98, column: 7, scope: !409)
!431 = !DILocation(line: 98, column: 5, scope: !409)
!432 = !DILocation(line: 99, column: 7, scope: !409)
!433 = !DILocation(line: 99, column: 5, scope: !409)
!434 = !DILocation(line: 100, column: 8, scope: !409)
!435 = !DILocation(line: 100, column: 7, scope: !409)
!436 = !DILocation(line: 100, column: 5, scope: !409)
!437 = !DILocation(line: 102, column: 9, scope: !409)
!438 = !DILocation(line: 102, column: 8, scope: !409)
!439 = !DILocation(line: 102, column: 3, scope: !409)
!440 = !DILocation(line: 103, column: 8, scope: !409)
!441 = !DILocation(line: 103, column: 3, scope: !409)
!442 = !DILocation(line: 104, column: 8, scope: !409)
!443 = !DILocation(line: 104, column: 3, scope: !409)
!444 = !DILocation(line: 105, column: 1, scope: !409)
!445 = distinct !DISubprogram(name: "test7", linkageName: "_Z5test7v", scope: !2, file: !2, line: 107, type: !41, scopeLine: 107, flags: DIFlagPrototyped, spFlags: DISPFlagDefinition, unit: !10, retainedNodes: !278)
!446 = !DILocalVariable(name: "n", scope: !445, file: !2, line: 108, type: !13)
!447 = !DILocation(line: 108, column: 7, scope: !445)
!448 = !DILocation(line: 109, column: 3, scope: !445)
!449 = !DILocalVariable(name: "x", scope: !445, file: !2, line: 110, type: !12)
!450 = !DILocation(line: 110, column: 8, scope: !445)
!451 = !DILocation(line: 110, column: 40, scope: !445)
!452 = !DILocation(line: 110, column: 38, scope: !445)
!453 = !DILocation(line: 110, column: 19, scope: !445)
!454 = !DILocation(line: 111, column: 8, scope: !445)
!455 = !DILocation(line: 111, column: 3, scope: !445)
!456 = !DILocation(line: 112, column: 1, scope: !445)
!457 = distinct !DISubprogram(name: "main", scope: !2, file: !2, line: 118, type: !137, scopeLine: 118, flags: DIFlagPrototyped, spFlags: DISPFlagDefinition, unit: !10, retainedNodes: !278)
!458 = !DILocalVariable(name: "i", scope: !459, file: !2, line: 119, type: !50)
!459 = distinct !DILexicalBlock(scope: !457, file: !2, line: 119, column: 3)
!460 = !DILocation(line: 119, column: 22, scope: !459)
!461 = !DILocation(line: 119, column: 8, scope: !459)
!462 = !DILocation(line: 119, column: 29, scope: !463)
!463 = distinct !DILexicalBlock(scope: !459, file: !2, line: 119, column: 3)
!464 = !DILocation(line: 119, column: 31, scope: !463)
!465 = !DILocation(line: 119, column: 3, scope: !459)
!466 = !DILocation(line: 120, column: 26, scope: !467)
!467 = distinct !DILexicalBlock(scope: !463, file: !2, line: 119, column: 78)
!468 = !DILocation(line: 120, column: 5, scope: !467)
!469 = !DILocation(line: 121, column: 14, scope: !467)
!470 = !DILocation(line: 121, column: 5, scope: !467)
!471 = !DILocation(line: 122, column: 3, scope: !467)
!472 = !DILocation(line: 119, column: 74, scope: !463)
!473 = !DILocation(line: 119, column: 3, scope: !463)
!474 = distinct !{!474, !465, !475, !350}
!475 = !DILocation(line: 122, column: 3, scope: !459)
!476 = !DILocation(line: 123, column: 3, scope: !457)
